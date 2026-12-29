import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app import storage


@pytest.fixture
def demo_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    storage.engine = engine
    storage.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setenv("WORKSPACE_API_TOKEN", "private-test-token")
    with TestClient(app) as client:
        yield client
    storage.Base.metadata.drop_all(engine)
    storage.DemoBase.metadata.drop_all(engine)
    engine.dispose()


def test_public_demo_workspace_needs_no_login_and_supports_project_history(demo_client):
    client_response = demo_client.post(
        "/api/demo/clients",
        json={"name": "Demo Bakery", "company": "Example only"},
    )
    assert client_response.status_code == 201, client_response.text
    client_id = client_response.json()["id"]

    project_response = demo_client.post(
        "/api/demo/projects",
        json={
            "client_id": client_id,
            "title": "Demo bakery website",
            "project_type": "web",
            "original_request": "Create a bakery website with online ordering.",
        },
    )
    assert project_response.status_code == 201, project_response.text
    project_id = project_response.json()["id"]
    assert project_response.json()["automation"]["reason"] == "disabled_in_public_demo"

    update = demo_client.patch(
        f"/api/demo/projects/{project_id}",
        json={"status": "awaiting_client", "budget": "To be confirmed"},
    )
    assert update.status_code == 200
    assert update.json()["status"] == "awaiting_client"

    detail = demo_client.get(f"/api/demo/projects/{project_id}")
    assert detail.status_code == 200
    assert [item["event"] for item in detail.json()["activity"]] == [
        "project_created",
        "project_updated",
    ]
    assert detail.json()["activity"][-1]["detail"]["changes"]["budget"] == {
        "before": "",
        "after": "To be confirmed",
    }


def test_public_demo_records_are_separate_from_private_workspace(demo_client):
    private_response = demo_client.post(
        "/api/clients",
        headers={"X-Workspace-Token": "private-test-token"},
        json={"name": "Private client"},
    )
    assert private_response.status_code == 201

    demo_response = demo_client.post(
        "/api/demo/clients",
        json={"name": "Public demo client"},
    )
    assert demo_response.status_code == 201

    private_names = [
        item["name"]
        for item in demo_client.get(
            "/api/clients", headers={"X-Workspace-Token": "private-test-token"}
        ).json()
    ]
    demo_names = [item["name"] for item in demo_client.get("/api/demo/clients").json()]

    assert "Private client" in private_names
    assert "Public demo client" not in private_names
    assert "Public demo client" in demo_names
    assert "Private client" not in demo_names


def test_private_workspace_routes_still_require_authentication(demo_client):
    assert demo_client.get("/api/clients").status_code == 401
    assert demo_client.get("/api/projects").status_code == 401
