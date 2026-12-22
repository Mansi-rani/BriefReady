"""BriefReady API and same-origin frontend host."""

from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from .config import settings
from .schemas import AnalyseRequest, AnalyseResponse, ReviewRequest, ReviewResponse
from .services.ai_extractor import ExtractionError, LocalExtractor, create_extractor
from .services.field_rules import project_fields
from .services.quote_checker import build_analysis

app = FastAPI(title="BriefReady API", version="1.0.0", description="Turn client messages into evidence-linked project briefs.")
EXAMPLE_TEXT = "I need a modern bakery website with online ordering. Launch in two weeks; we can launch after two months."


def analyse_request(payload: AnalyseRequest, extractor, engine: str) -> AnalyseResponse:
    invalid = (set(payload.reviewed_fields) | set(payload.reviewed_evidence) | set(payload.reviewed_at)) - set(project_fields(payload.project_type))
    if invalid:
        raise HTTPException(status_code=422, detail="Reviewed fields must belong to the selected project type.")
    sources = [payload.client_text, *payload.prior_replies]
    if payload.reply_text:
        sources.append(payload.reply_text)
    if hasattr(extractor, "extract_many"):
        candidates = extractor.extract_many(sources, payload.project_type)
    else:
        candidates = [extractor.extract(text, payload.project_type) for text in sources]
    client_candidates = candidates[0]
    reply_candidates = candidates[-1] if payload.reply_text else []
    prior_replies = list(zip(payload.prior_replies, candidates[1:1 + len(payload.prior_replies)]))
    analysis = build_analysis(payload.client_text, payload.reply_text, payload.project_type,
                              client_candidates, reply_candidates, payload.reviewed_fields, prior_replies,
                              payload.reviewed_evidence, payload.reviewed_at)
    return AnalyseResponse(request_id=str(uuid4()), project_type=payload.project_type,
                           client_text=payload.client_text, reply_text=payload.reply_text,
                           prior_replies=payload.prior_replies, analysis=analysis, engine=engine)


@app.get("/health")
def health():
    return {"status": "ok", "extraction_mode": settings.extraction_mode}


@app.get("/example", response_model=AnalyseResponse)
def example():
    """Return an offline example without calling a paid provider."""
    return analyse_request(AnalyseRequest(client_text=EXAMPLE_TEXT), LocalExtractor(), "local")


@app.post("/analyse", response_model=AnalyseResponse)
def analyse(payload: AnalyseRequest):
    try:
        extractor = create_extractor(settings)
        return analyse_request(payload, extractor, settings.extraction_mode)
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


frontend = Path(__file__).resolve().parents[2] / "frontend"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
