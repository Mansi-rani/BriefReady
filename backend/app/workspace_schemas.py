"""Contracts for the authenticated client/project workspace API."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

ProjectType = Literal["web", "mobile", "branding", "software", "business", "other"]
ProjectStatus = Literal["discovery", "awaiting_client", "ready", "in_progress", "completed", "archived"]

class WorkspaceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class ClientCreate(WorkspaceModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(default="", max_length=254)
    company: str = Field(default="", max_length=160)

class ProjectCreate(WorkspaceModel):
    client_id: str = Field(min_length=1, max_length=36)
    title: str = Field(min_length=1, max_length=200)
    project_type: ProjectType = "web"
    original_request: str = Field(min_length=1, max_length=12000)
    latest_reply: str = Field(default="", max_length=8000)
    analysis: dict | None = None
    status: ProjectStatus = "discovery"
    deadline: str = Field(default="", max_length=120)
    budget: str = Field(default="", max_length=120)

class ProjectUpdate(WorkspaceModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    latest_reply: str | None = Field(default=None, max_length=8000)
    analysis: dict | None = None
    status: ProjectStatus | None = None
    deadline: str | None = Field(default=None, max_length=120)
    budget: str | None = Field(default=None, max_length=120)

class ActivityCreate(WorkspaceModel):
    event: str = Field(min_length=1, max_length=80)
    detail: dict = Field(default_factory=dict)
