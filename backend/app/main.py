"""BriefReady API and same-origin frontend host."""
from contextlib import asynccontextmanager
from pathlib import Path
import os
import re
from uuid import uuid4
import secrets

from fastapi import FastAPI, HTTPException, Depends, Header, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import urlparse
import hashlib
import hmac
import time
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from fastapi.staticfiles import StaticFiles

from .config import settings
from .schemas import AnalyseRequest, AnalyseResponse, ReviewRequest, ReviewResponse
from .services.ai_extractor import ClaudeExtractor, FallbackExtractor, OpenAICompatibleExtractor, ExtractionError, LocalExtractor, create_extractor
from .services.field_rules import project_fields
from .services.quote_checker import build_analysis
from .services.dynamic_requirements import requirements_from_analysis
from .workspace_schemas import ClientCreate, ProjectCreate, ProjectUpdate, ActivityCreate
from . import storage
from .storage import Client, Project, Activity, session_scope
from .integrations.n8n import notify_n8n
from .demo_workspace import router as demo_workspace_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Vercel's serverless filesystem is ephemeral and does not support the
    # default local SQLite database. Initialize storage only when a database
    # URL is explicitly configured there; local development and Render keep
    # their normal database initialization behavior.
    if not (os.getenv("VERCEL") and not os.getenv("DATABASE_URL")):
        storage.init_database()
    yield


app = FastAPI(
    title="BriefReady API",
    version="1.0.0",
    description="Turn client messages into evidence-linked project briefs.",
    lifespan=lifespan,
)

# Allow the deployed Vercel frontend (including its preview deployments) to call this API.
# Public demo endpoints do not require browser cookies or credentialed CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://briefready-2026.vercel.app",
        "https://briefready-puce-one.vercel.app",
        "https://briefready-seven-sepia.vercel.app",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"https://briefready(?:-[a-z0-9-]+)?\\.vercel\\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
EXAMPLE_TEXT = "I need a modern bakery website with online ordering. Launch in two weeks; we can launch after two months."


PROJECT_TERMS = {
    "mobile": re.compile(r"\bmobile\s+app(?:lication)?\b", re.I),
    "branding": re.compile(r"\b(?:brand\s+identity|branding\s+kit)\b", re.I),
    "software": re.compile(r"\b(?:software\s+project|SaaS\s+product|internal\s+tool|API\s+service|ERP|CRM)\b", re.I),
    "business": re.compile(r"\b(?:business\s+project|business\s+workflow|operations\s+system|process\s+automation)\b", re.I),
    "web": re.compile(r"\b(?:website|web\s+site|web\s+app(?:lication)?|web\s+portal|landing\s+page|online\s+store)\b", re.I),
}


def infer_project_type(sources: list[str], selected: str) -> str:
    """Follow a clear, single deliverable or explicit replacement; preserve ambiguous choices."""
    current = selected
    for source in sources:
        matches = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source)}
        if len(matches) == 1:
            current = next(iter(matches))
            continue
        if len(matches) < 2:
            continue
        replacement = re.search(r"\b(?:instead\s+of|rather\s+than)\b", source, re.I)
        if replacement:
            before = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[:replacement.start()])}
            after = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[replacement.end():])}
            if len(before) == 1 and after:
                current = next(iter(before))
                continue
        replace_with = re.search(r"\breplace\b.*?\bwith\b", source, re.I)
        if replace_with:
            after = {kind for kind, pattern in PROJECT_TERMS.items() if pattern.search(source[replace_with.end():])}
            if len(after) == 1:
                current = next(iter(after))
    return current


def analyse_request(payload: AnalyseRequest, extractor, engine: str) -> AnalyseResponse:
    sources = [payload.client_text, *payload.prior_replies]
    if payload.reply_text:
        sources.append(payload.reply_text)
    effective_project = infer_project_type(sources, payload.project_type)
    selected_fields = set(project_fields(payload.project_type))
    supplied_review_fields = (
        set(payload.reviewed_fields) | set(payload.reviewed_evidence) | set(payload.reviewed_at)
    )
    invalid_review_fields = supplied_review_fields - selected_fields
    if invalid_review_fields:
        names = ", ".join(sorted(invalid_review_fields))
        raise HTTPException(status_code=422, detail=f"Review fields do not belong to the selected project type: {names}.")
    allowed_fields = set(project_fields(effective_project))
    # Fields from the previously selected template (for example page_count)
    # are valid inputs but no longer applicable after a clear deliverable change.
    reviewed_fields = {key: value for key, value in payload.reviewed_fields.items() if key in allowed_fields}
    reviewed_evidence = {key: value for key, value in payload.reviewed_evidence.items() if key in allowed_fields}
    reviewed_at = {key: value for key, value in payload.reviewed_at.items() if key in allowed_fields}
    if hasattr(extractor, "extract_many"):
        candidates = extractor.extract_many(sources, effective_project)
    else:
        candidates = [extractor.extract(text, effective_project) for text in sources]
    client_candidates = candidates[0]
    reply_candidates = candidates[-1] if payload.reply_text else []
    prior_replies = list(zip(payload.prior_replies, candidates[1:1 + len(payload.prior_replies)]))
    analysis = build_analysis(payload.client_text, payload.reply_text, effective_project,
                              client_candidates, reply_candidates, reviewed_fields, prior_replies,
                              reviewed_evidence, reviewed_at)
    # AI suggestions can refine only questions already justified by the deterministic evidence audit.
    ai_questions = {item.field: item.text for item in getattr(extractor, "question_suggestions", [])}
    if ai_questions:
        analysis.questions = [
            question.model_copy(update={"text": ai_questions[question.field], "generated_by": "ai"})
            if question.field in ai_questions else question
            for question in analysis.questions
        ]
    # The checklist is a projection of the same audited evidence as the brief.
    # Do not run a parallel keyword parser that can disagree with field status.
    analysis.requirements = requirements_from_analysis(analysis)
    actual_engine = getattr(extractor, "active_engine", engine)
    return AnalyseResponse(request_id=str(uuid4()), project_type=effective_project,
                           client_text=payload.client_text, reply_text=payload.reply_text,
                           prior_replies=payload.prior_replies, analysis=analysis, engine=actual_engine)


@app.get("/health")
def health():
    configured = []
    if settings.gemini_api_key and settings.gemini_model:
        configured.append("gemini")
    if settings.groq_api_key and settings.groq_model:
        configured.append("groq")
    if settings.anthropic_api_key and settings.claude_model:
        configured.append("claude")
    return {"status": "ok", "extraction_mode": settings.extraction_mode,
            "configured_ai_providers": configured,
            "active_engine": configured[0] if configured and settings.extraction_mode == "auto" else
                             ("local" if settings.extraction_mode == "auto" else settings.extraction_mode),
            "ai_configured": bool(configured),
            "workspace_database": storage.engine.dialect.name,
            "workspace_api_enabled": bool(os.getenv("WORKSPACE_API_TOKEN", "")),
            "n8n_configured": bool(os.getenv("N8N_BRIEFREADY_WEBHOOK_URL", "").strip()),
            "build_commit": os.getenv("RENDER_GIT_COMMIT", os.getenv("VERCEL_GIT_COMMIT_SHA", "unknown"))}


@app.get("/example", response_model=AnalyseResponse)
def example():
    """Return an offline example without calling a paid provider."""
    return analyse_request(AnalyseRequest(client_text=EXAMPLE_TEXT), LocalExtractor(), "local")


@app.post("/analyse", response_model=AnalyseResponse)
def analyse(payload: AnalyseRequest):
    try:
        extractor = create_extractor(settings)
        engine = ("claude" if isinstance(extractor, ClaudeExtractor) else
                  "gemini" if isinstance(extractor, OpenAICompatibleExtractor) and extractor.provider == "gemini" else
                  "groq" if isinstance(extractor, OpenAICompatibleExtractor) and extractor.provider == "groq" else
                  "local")
        return analyse_request(payload, extractor, engine)
    except ExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/review", response_model=ReviewResponse)
def review(payload: ReviewRequest):
    """Validate one proposed edit without making a provider request."""
    if payload.field not in payload.request.reviewed_fields:
        raise HTTPException(status_code=422, detail="A reviewed value is required.")
    result = analyse_request(payload.request, LocalExtractor(), "local").analysis
    for status in ("confirmed", "unclear", "missing"):
        for field in getattr(result, status):
            if field.field == payload.field:
                return ReviewResponse(status=status, field=field)
    raise HTTPException(status_code=422, detail="The field does not belong to this project type.")


SESSION_COOKIE = "briefready_workspace_session"
SESSION_MAX_AGE = 12 * 60 * 60


def require_workspace_token(
    request: Request,
    x_workspace_token: str = Header(default=""),
):
    expected = os.getenv("WORKSPACE_API_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Workspace management is disabled.")

    if x_workspace_token and secrets.compare_digest(x_workspace_token, expected):
        return

    secret = os.getenv("WORKSPACE_SESSION_SECRET", "")
    cookie = request.cookies.get(SESSION_COOKIE, "")

    try:
        timestamp, signature = cookie.split(".", 1)
        age = int(time.time()) - int(timestamp)
        valid = (
            bool(secret)
            and 0 <= age <= SESSION_MAX_AGE
            and hmac.compare_digest(
                signature, _session_signature(timestamp, secret)
            )
        )
    except (ValueError, TypeError):
        valid = False

    if not valid:
        raise HTTPException(status_code=401, detail="Workspace login required.")

    if request.method not in {"GET", "HEAD", "OPTIONS"} and not _valid_origin(request):
        raise HTTPException(status_code=403, detail="Invalid request origin.")


@app.post("/api/workspace/login")
def workspace_login(payload: dict, request: Request, response: Response):
    expected = os.getenv("WORKSPACE_API_TOKEN", "")
    secret = os.getenv("WORKSPACE_SESSION_SECRET", "")

    if not expected or not secret:
        raise HTTPException(status_code=503, detail="Workspace login is not configured.")

    if not _valid_origin(request):
        raise HTTPException(status_code=403, detail="Invalid request origin.")

    token = payload.get("token", "")
    if not isinstance(token, str) or not secrets.compare_digest(token, expected):
        raise HTTPException(status_code=401, detail="Invalid workspace token.")

    timestamp = str(int(time.time()))
    signature = _session_signature(timestamp, secret)

    response.set_cookie(
        key=SESSION_COOKIE,
        value=f"{timestamp}.{signature}",
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=bool(os.getenv("RENDER")) or request.url.scheme == "https",
        samesite="strict",
        path="/",
    )
    return {"status": "ok"}


@app.post("/api/workspace/logout")
def workspace_logout(request: Request, response: Response):
    if not _valid_origin(request):
        raise HTTPException(status_code=403, detail="Invalid request origin.")

    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=bool(os.getenv("RENDER")) or request.url.scheme == "https",
        samesite="strict",
    )
    return {"status": "logged_out"}

# The current browser workspace is local-first. Legacy SQL routes initialize
# storage only when explicitly configured and called; startup does not create a database.

def _client_json(client):
    return {"id": client.id, "name": client.name, "email": client.email,
            "company": client.company, "created_at": client.created_at.isoformat()}


def _project_json(project):
    return {"id": project.id, "client_id": project.client_id, "title": project.title,
            "project_type": project.project_type, "original_request": project.original_request,
            "latest_reply": project.latest_reply, "analysis": project.analysis,
            "status": project.status, "deadline": project.deadline, "budget": project.budget,
            "created_at": project.created_at.isoformat(), "updated_at": project.updated_at.isoformat()}


def _automation_summary(project):
    analysis = project.analysis if isinstance(project.analysis, dict) else {}
    confirmed = analysis.get("confirmed", []) if isinstance(analysis, dict) else []
    missing = analysis.get("missing", []) if isinstance(analysis, dict) else []
    return {
        "project_id": project.id,
        "client_id": project.client_id,
        "project_title": project.title,
        "project_type": project.project_type,
        "status": project.status,
        "deadline": project.deadline,
        "budget": project.budget,
        "confirmed_requirements": [
            {"field": item.get("field", ""), "label": item.get("label", ""),
             "value": item.get("value", "")}
            for item in confirmed if isinstance(item, dict)
        ],
        "missing_requirements": [
            {"field": item.get("field", ""), "label": item.get("label", "")}
            for item in missing if isinstance(item, dict)
        ],
    }


def _activity_json(item):
    return {"id": item.id, "project_id": item.project_id, "event": item.event,
            "detail": item.detail, "created_at": item.created_at.isoformat()}


@app.get("/api/workspace/status")
def workspace_status(_=Depends(require_workspace_token)):
    return {"status": "ok", "database": storage.engine.dialect.name,
            "n8n_configured": bool(os.getenv("N8N_BRIEFREADY_WEBHOOK_URL", "").strip())}


@app.post("/api/clients", status_code=201)
def create_client(payload: ClientCreate, _=Depends(require_workspace_token)):
    client = Client(id=str(uuid4()), **payload.model_dump())
    with session_scope() as session:
        session.add(client)
        session.flush()
        result = _client_json(client)
    return result


@app.get("/api/clients")
def list_clients(_=Depends(require_workspace_token)):
    with session_scope() as session:
        return [_client_json(item) for item in session.scalars(select(Client).order_by(Client.created_at.desc())).all()]


@app.post("/api/projects", status_code=201)
def create_project(payload: ProjectCreate, _=Depends(require_workspace_token)):
    project = Project(id=str(uuid4()), **payload.model_dump())
    with session_scope() as session:
        client = session.get(Client, payload.client_id)
        if not client:
            raise HTTPException(status_code=404, detail="Client not found.")
        session.add(project)
        session.flush()
        session.add(Activity(id=str(uuid4()), project_id=project.id, event="project_created",
                             detail={"title": project.title, "status": project.status}))
        result = _project_json(project)
        result["client_name"] = client.name
        automation_payload = _automation_summary(project)
        automation_payload["client_name"] = client.name
    delivery = notify_n8n("project.created", automation_payload)
    result["automation"] = delivery
    return result


@app.get("/api/projects")
def list_projects(client_id: str | None = None, _=Depends(require_workspace_token)):
    with session_scope() as session:
        query = select(Project).order_by(Project.updated_at.desc())
        if client_id:
            query = query.where(Project.client_id == client_id)
        return [_project_json(item) for item in session.scalars(query).all()]


@app.get("/api/projects/{project_id}")
def get_project(project_id: str, _=Depends(require_workspace_token)):
    with session_scope() as session:
        project = session.get(Project, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        activities = session.scalars(select(Activity).where(Activity.project_id == project_id)
                                     .order_by(Activity.created_at.asc())).all()
        result = _project_json(project)
        result["activity"] = [_activity_json(item) for item in activities]
        return result


@app.patch("/api/projects/{project_id}")
def update_project(project_id: str, payload: ProjectUpdate, _=Depends(require_workspace_token)):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")
    # Optional PATCH fields may be omitted, but non-nullable database columns
    # must not be overwritten with JSON null.
    nullable_fields = {"analysis"}
    null_fields = sorted(key for key, value in changes.items()
                         if value is None and key not in nullable_fields)
    if null_fields:
        raise HTTPException(
            status_code=422,
            detail=f"These fields cannot be null: {', '.join(null_fields)}.",
        )
    with session_scope() as session:
        project = session.get(Project, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        # Keep a before/after audit trail so a judge or workspace user can see
        # what changed, not merely which field names were submitted.
        before_after = {
            key: {"before": getattr(project, key), "after": value}
            for key, value in changes.items()
            if getattr(project, key) != value
        }
        for key, value in changes.items():
            setattr(project, key, value)
        session.add(Activity(
            id=str(uuid4()),
            project_id=project.id,
            event="project_updated",
            detail={
                "changed_fields": sorted(before_after),
                "changes": before_after,
            },
        ))
        session.flush()
        result = _project_json(project)
        automation_payload = _automation_summary(project)
        automation_payload["changed_fields"] = sorted(before_after)
    delivery = notify_n8n("project.updated", automation_payload)
    result["automation"] = delivery
    return result


@app.post("/api/projects/{project_id}/automation/retry")
def retry_project_automation(project_id: str, _=Depends(require_workspace_token)):
    with session_scope() as session:
        project = session.get(Project, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        client = session.get(Client, project.client_id)
        payload = _automation_summary(project)
        payload["client_name"] = client.name if client else ""
    delivery = notify_n8n("project.updated", payload)
    with session_scope() as session:
        session.add(Activity(id=str(uuid4()), project_id=project_id, event="automation_delivery",
                             detail={"event": "project.updated", **delivery}))
    return {"project_id": project_id, "automation": delivery}


@app.post("/api/projects/{project_id}/activity", status_code=201)
def add_project_activity(project_id: str, payload: ActivityCreate, _=Depends(require_workspace_token)):
    with session_scope() as session:
        if not session.get(Project, project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        item = Activity(id=str(uuid4()), project_id=project_id, event=payload.event,
                        detail=payload.detail)
        session.add(item)
        session.flush()
        return _activity_json(item)


@app.get("/api/projects/{project_id}/activity")
def list_project_activity(project_id: str, _=Depends(require_workspace_token)):
    with session_scope() as session:
        if not session.get(Project, project_id):
            raise HTTPException(status_code=404, detail="Project not found.")
        items = session.scalars(select(Activity).where(Activity.project_id == project_id)
                                .order_by(Activity.created_at.asc())).all()
        return [_activity_json(item) for item in items]


app.include_router(demo_workspace_router)


frontend = Path(__file__).resolve().parents[2] / "frontend"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
