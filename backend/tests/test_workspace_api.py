import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app import storage


@pytest.fixture
def workspace_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    storage.engine = engine
    storage.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    storage.Base.metadata.create_all(engine)
    monkeypatch.setenv("WORKSPACE_API_TOKEN", "test-workspace-token")
    with TestClient(app) as client:
        yield client
    storage.Base.metadata.drop_all(engine)
    engine.dispose()


def headers():
    return {"X-Workspace-Token": "test-workspace-token"}


def test_workspace_api_requires_token(workspace_client):
    response = workspace_client.get("/api/clients")
    assert response.status_code == 401


def test_client_project_persistence_and_activity(workspace_client):
    client_response = workspace_client.post(
        "/api/clients",
        headers=headers(),
        json={"name": "Bakery owner", "email": "owner@example.test", "company": "Sweet Treats"},
    )
    assert client_response.status_code == 201, client_response.text
    client_id = client_response.json()["id"]

    project_response = workspace_client.post(
        "/api/projects",
        headers=headers(),
        json={
            "client_id": client_id,
            "title": "Bakery ordering website",
            "project_type": "web",
            "original_request": "We need a bakery website with online ordering.",
            "status": "discovery",
        },
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()
    project_id = project["id"]
    assert project["automation"]["configured"] is False

    update = workspace_client.patch(
        f"/api/projects/{project_id}",
        headers=headers(),
        json={"status": "awaiting_client", "budget": "₹40,000–₹60,000"},
    )
    assert update.status_code == 200
    assert update.json()["status"] == "awaiting_client"

    fetched = workspace_client.get(f"/api/projects/{project_id}", headers=headers())
    assert fetched.status_code == 200
    assert fetched.json()["budget"] == "₹40,000–₹60,000"
    activity = fetched.json()["activity"]
    assert [item["event"] for item in activity] == ["project_created", "project_updated"]
    update_audit = activity[-1]["detail"]
    assert update_audit["changed_fields"] == ["budget", "status"]
    assert update_audit["changes"]["status"] == {
        "before": "discovery", "after": "awaiting_client"
    }
    assert update_audit["changes"]["budget"] == {
        "before": "", "after": "₹40,000–₹60,000"
    }

    listed = workspace_client.get("/api/projects", headers=headers())
    assert listed.status_code == 200
    assert len(listed.json()) == 1



def test_project_patch_rejects_null_for_required_fields(workspace_client):
    client = workspace_client.post(
        "/api/clients", headers=headers(), json={"name": "Test client"}
    ).json()
    project = workspace_client.post("/api/projects", headers=headers(), json={
        "client_id": client["id"],
        "title": "Test project",
        "original_request": "Create a website.",
    }).json()

    response = workspace_client.patch(
        f"/api/projects/{project['id']}",
        headers=headers(),
        json={"status": None},
    )
    assert response.status_code == 422
    assert "cannot be null" in response.json()["detail"]
    assert "status" in response.json()["detail"]

    unchanged = workspace_client.get(
        f"/api/projects/{project['id']}", headers=headers()
    ).json()
    assert unchanged["status"] == "discovery"
    assert [item["event"] for item in unchanged["activity"]] == ["project_created"]


def test_project_patch_allows_clearing_nullable_analysis(workspace_client):
    client = workspace_client.post(
        "/api/clients", headers=headers(), json={"name": "Test client"}
    ).json()
    project = workspace_client.post("/api/projects", headers=headers(), json={
        "client_id": client["id"],
        "title": "Test project",
        "original_request": "Create a website.",
        "analysis": {"confirmed": [{"field": "goal", "value": "Website"}]},
    }).json()

    response = workspace_client.patch(
        f"/api/projects/{project['id']}",
        headers=headers(),
        json={"analysis": None},
    )
    assert response.status_code == 200
    assert response.json()["analysis"] is None


def test_project_requires_existing_client(workspace_client):
    response = workspace_client.post(
        "/api/projects",
        headers=headers(),
        json={"client_id": "missing", "title": "Test", "original_request": "Build a site."},
    )
    assert response.status_code == 404


def test_workspace_disabled_without_server_token(monkeypatch):
    monkeypatch.delenv("WORKSPACE_API_TOKEN", raising=False)
    with TestClient(app) as client:
        response = client.get("/api/clients", headers=headers())
    assert response.status_code == 503


def test_n8n_delivery_requires_shared_secret(monkeypatch):
    from app.integrations import n8n

    monkeypatch.setenv("N8N_BRIEFREADY_WEBHOOK_URL", "https://example.test/webhook")
    monkeypatch.delenv("N8N_BRIEFREADY_WEBHOOK_SECRET", raising=False)
    result = n8n.notify_n8n("project.created", {"project_id": "p1"})
    assert result == {"configured": True, "delivered": False, "reason": "secret_missing"}


def test_n8n_delivery_sends_authenticated_minimal_event(monkeypatch):
    from app.integrations import n8n
    from contextlib import contextmanager

    captured = {}
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): return False

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["secret"] = request.get_header("X-briefready-secret")
        captured["timeout"] = timeout
        captured["body"] = request.data.decode("utf-8")
        return Response()

    monkeypatch.setenv("N8N_BRIEFREADY_WEBHOOK_URL", "https://example.test/webhook")
    monkeypatch.setenv("N8N_BRIEFREADY_WEBHOOK_SECRET", "server-only-secret")
    monkeypatch.setattr(n8n, "urlopen", fake_urlopen)
    result = n8n.notify_n8n("project.created", {"project_id": "p1", "confirmed_requirements": []})
    assert result == {"configured": True, "delivered": True}
    assert captured["secret"] == "server-only-secret"
    assert captured["timeout"] == 5
    assert '"event": "project.created"' in captured["body"]
    assert "original_request" not in captured["body"]


def test_manual_automation_retry_is_audited(workspace_client):
    client = workspace_client.post("/api/clients", headers=headers(),
                                   json={"name": "Test client"}).json()
    project = workspace_client.post("/api/projects", headers=headers(), json={
        "client_id": client["id"], "title": "Test project",
        "original_request": "Create a website.",
    }).json()
    retry = workspace_client.post(
        f"/api/projects/{project['id']}/automation/retry", headers=headers()
    )
    assert retry.status_code == 200
    assert retry.json()["automation"]["configured"] is False
    detail = workspace_client.get(f"/api/projects/{project['id']}", headers=headers()).json()
    assert detail["activity"][-1]["event"] == "automation_delivery"
