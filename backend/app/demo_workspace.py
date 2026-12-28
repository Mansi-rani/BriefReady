"""Unauthenticated public demo workspace, isolated from private workspace tables.

Demo records are stored in dedicated demo_* tables. Never use this API for real
client information: the demo workspace is public to visitors of the application.
"""
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from . import storage
from .storage import DemoClient, DemoProject, DemoActivity
from .workspace_schemas import ClientCreate, ProjectCreate, ProjectUpdate

router = APIRouter(prefix="/api/demo", tags=["public demo workspace"])


def _client_json(client):
    return {
        "id": client.id,
        "name": client.name,
        "email": client.email,
        "company": client.company,
        "created_at": client.created_at.isoformat(),
    }


def _project_json(project):
    return {
        "id": project.id,
        "client_id": project.client_id,
        "title": project.title,
        "project_type": project.project_type,
        "original_request": project.original_request,
        "latest_reply": project.latest_reply,
        "analysis": project.analysis,
        "status": project.status,
        "deadline": project.deadline,
        "budget": project.budget,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


def _activity_json(item):
    return {
        "id": item.id,
        "project_id": item.project_id,
        "event": item.event,
        "detail": item.detail,
        "created_at": item.created_at.isoformat(),
    }


@router.get("/status")
def demo_status():
    return {"status": "ok", "workspace": "public-demo", "private_data_access": False}


@router.post("/clients", status_code=201)
def create_demo_client(payload: ClientCreate):
    client = DemoClient(id=str(uuid4()), **payload.model_dump())
    with storage.session_scope() as session:
        session.add(client)
        session.flush()
        return _client_json(client)


@router.get("/clients")
def list_demo_clients():
    with storage.session_scope() as session:
        clients = session.scalars(
            select(DemoClient).order_by(DemoClient.created_at.desc())
        ).all()
        return [_client_json(item) for item in clients]


@router.post("/projects", status_code=201)
def create_demo_project(payload: ProjectCreate):
    project = DemoProject(id=str(uuid4()), **payload.model_dump())
    with storage.session_scope() as session:
        client = session.get(DemoClient, payload.client_id)
        if not client:
            raise HTTPException(status_code=404, detail="Demo client not found.")
        session.add(project)
        session.flush()
        session.add(DemoActivity(
            id=str(uuid4()),
            project_id=project.id,
            event="project_created",
            detail={"title": project.title, "status": project.status},
        ))
        result = _project_json(project)
        result["client_name"] = client.name
        result["automation"] = {"configured": False, "delivered": False, "reason": "disabled_in_public_demo"}
        return result


@router.get("/projects")
def list_demo_projects(client_id: str | None = None):
    with storage.session_scope() as session:
        query = select(DemoProject).order_by(DemoProject.updated_at.desc())
        if client_id:
            query = query.where(DemoProject.client_id == client_id)
        return [_project_json(item) for item in session.scalars(query).all()]


@router.get("/projects/{project_id}")
def get_demo_project(project_id: str):
    with storage.session_scope() as session:
        project = session.get(DemoProject, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Demo project not found.")
        activities = session.scalars(
            select(DemoActivity)
            .where(DemoActivity.project_id == project_id)
            .order_by(DemoActivity.created_at.asc())
        ).all()
        result = _project_json(project)
        result["activity"] = [_activity_json(item) for item in activities]
        return result


@router.patch("/projects/{project_id}")
def update_demo_project(project_id: str, payload: ProjectUpdate):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one field to update.")
    nullable_fields = {"analysis"}
    null_fields = sorted(
        key for key, value in changes.items()
        if value is None and key not in nullable_fields
    )
    if null_fields:
        raise HTTPException(
            status_code=422,
            detail=f"These fields cannot be null: {', '.join(null_fields)}.",
        )

    with storage.session_scope() as session:
        project = session.get(DemoProject, project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Demo project not found.")
        before_after = {
            key: {"before": getattr(project, key), "after": value}
            for key, value in changes.items()
            if getattr(project, key) != value
        }
        for key, value in changes.items():
            setattr(project, key, value)
        session.add(DemoActivity(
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
        result["automation"] = {"configured": False, "delivered": False, "reason": "disabled_in_public_demo"}
        return result
