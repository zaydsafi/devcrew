"""Request body models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

ALLOWED_TOOLS = ["read_file", "list_files", "search_code", "write_file", "run_command"]


class OpenProject(BaseModel):
    path: str = Field(min_length=1)
    team_id: str = ""


class CreateProject(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_dir: str = ""  # empty = the DevCrew workspaces folder
    team_id: str = ""


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CloneProject(BaseModel):
    url: str = Field(min_length=1)
    parent_dir: str = ""  # empty = the DevCrew workspaces folder
    name: str = ""
    team_id: str = ""


class ProjectPatch(BaseModel):
    team_id: str | None = Field(default=None, min_length=1)
    name: str | None = Field(default=None, max_length=100)
    archived: bool | None = None


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class WriteFile(BaseModel):
    project_id: str
    path: str = Field(min_length=1)
    content: str


class SetModel(BaseModel):
    model: str = ""
    fallback_model: str = ""


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=160)
    system_prompt: str = Field(min_length=1, max_length=20_000)
    model: str = ""
    fallback_model: str = ""
    output: str = Field(default="text", pattern="^(text|plan|files|docs)$")
    tools: list[str] = []
    permissions: dict[str, bool] = {}
    limits: dict[str, Any] = {}


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    role: str | None = Field(default=None, min_length=1, max_length=160)
    system_prompt: str | None = Field(default=None, min_length=1, max_length=20_000)
    model: str | None = None
    fallback_model: str | None = None
    output: str | None = Field(default=None, pattern="^(text|plan|files|docs)$")
    tools: list[str] | None = None
    permissions: dict[str, bool] | None = None
    enabled: bool | None = None


class AgentTestIn(BaseModel):
    input: str = Field(min_length=1, max_length=4000)
    model: str = ""


class AgentImport(BaseModel):
    agents: list[AgentIn] = Field(min_length=1, max_length=100)


class WorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    graph: dict[str, Any]


class FromTemplate(BaseModel):
    template_id: str
    name: str = ""


class PromptIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=8000)
    tags: str = Field(default="", max_length=200)


class DocumentIn(BaseModel):
    project_id: str
    name: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=200_000)


class AgentMessageIn(BaseModel):
    project_id: str
    run_id: str = ""
    to_agent: str = "*"
    content: str = Field(min_length=1, max_length=4000)


class SteerIn(BaseModel):
    agent_id: str = "*"
    message: str = Field(min_length=1, max_length=4000)


class CreateRun(BaseModel):
    project_id: str
    request: str = Field(min_length=1, max_length=20_000)
    mode: str = "act"
    workflow_id: str = ""


class Decide(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class SetKey(BaseModel):
    key: str = Field(min_length=1)
    base_url: str = ""


class TestProvider(BaseModel):
    model: str = ""
    base_url: str = ""


class ChatRequest(BaseModel):
    project_id: str
    message: str = Field(min_length=1)
    model: str = ""
    history: list[dict[str, str]] = []


class MemoryIn(BaseModel):
    project_id: str
    kind: str = "note"
    content: str = Field(min_length=1)


class CompareRequest(BaseModel):
    request: str = Field(min_length=1)
    models: list[str] = Field(min_length=1, max_length=4)


class ImportBackup(BaseModel):
    settings: dict[str, Any] = {}
    memories: list[dict[str, Any]] = []
    agents: list[dict[str, Any]] = []
    workflows: list[dict[str, Any]] = []


# ------------------------------------------------------------------ auth
class SetupIn(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class UserIn(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=8, max_length=200)
    role: str = Field(default="member", pattern="^(admin|member|viewer)$")
    team_id: str = ""


class UserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(admin|member|viewer)$")
    password: str | None = Field(default=None, min_length=8, max_length=200)
    team_id: str | None = None
    disabled: bool | None = None


class TeamPlanIn(BaseModel):
    plan: str = Field(min_length=1, max_length=20)


class ApiKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class InviteIn(BaseModel):
    role: str = Field(default="member", pattern="^(member|viewer)$")


class JoinIn(BaseModel):
    token: str = Field(min_length=8, max_length=200)
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=8, max_length=200)


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=200)
    new: str = Field(min_length=8, max_length=200)


# ------------------------------------------------------------------ automation and tools
class ScheduleIn(BaseModel):
    project_id: str
    request: str = Field(min_length=1, max_length=20_000)
    interval_minutes: int = Field(ge=1, le=10080)
    mode: str = Field(default="act", pattern="^(act|autonomous|plan|workflow)$")
    workflow_id: str = ""
    enabled: bool = True
    at_time: str = Field(default="", max_length=5)  # HH:MM UTC; empty = use the interval
    max_retries: int = Field(default=0, ge=0, le=5)
    then_request: str = Field(default="", max_length=20_000)  # run after a successful run


class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    kind: str = Field(default="phone", pattern="^(phone|computer)$")


class DeviceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    allowed: bool | None = None


class DeviceCommandIn(BaseModel):
    action: str = Field(min_length=2, max_length=40)
    args: dict[str, Any] = {}


class TriggerIn(BaseModel):
    project_id: str
    branch: str = Field(default="main", min_length=1, max_length=120)
    request: str = Field(min_length=1, max_length=20_000)
    mode: str = Field(default="act", pattern="^(act|autonomous|plan|workflow)$")
    workflow_id: str = ""
    check_minutes: int = Field(default=5, ge=1, le=1440)


class WebhookIn(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    events: str = Field(default="*", max_length=300)


class WebResearchIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


class BrowserIn(BaseModel):
    action: str = Field(default="read", pattern="^(read|click|fill)$")
    url: str = Field(min_length=8, max_length=1000)
    selector: str = Field(default="", max_length=300)
    value: str = Field(default="", max_length=4000)
    submit_selector: str = Field(default="", max_length=300)


class ApiTestIn(BaseModel):
    method: str = Field(default="GET", pattern="^(GET|POST|PUT|PATCH|DELETE|HEAD)$")
    url: str = Field(min_length=8, max_length=1000)
    headers: dict[str, str] = {}
    body: Any = None


class DbTestIn(BaseModel):
    project_id: str
    path: str = Field(min_length=1)
    sql: str = Field(min_length=1, max_length=4000)


class McpServerIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    command: str = Field(min_length=1, max_length=300)
    args: list[str] = []
    env: dict[str, str] = {}


class McpCallIn(BaseModel):
    tool: str = Field(min_length=1)
    arguments: dict[str, Any] = {}


class PluginIn(BaseModel):
    name: str = Field(pattern="^[a-z0-9][a-z0-9_-]{1,39}$")
    code: str = Field(min_length=10, max_length=100_000)


class PluginCallIn(BaseModel):
    tool: str = Field(min_length=1, max_length=80)
    args: dict[str, Any] = {}


class EvalCase(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    expect: str = ""
    expect_json: bool = False


class EvalSuiteIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=400)
    cases: list[EvalCase] = Field(min_length=1, max_length=20)


class EvalRunIn(BaseModel):
    targets: list[str] = Field(min_length=1, max_length=6)
