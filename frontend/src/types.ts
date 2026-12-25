export type Workspace = { name: string; path: string; projects: number };

export type Project = { id: string; name: string; path: string; created_at: string; last_opened_at: string; team_id?: string; archived?: boolean };

export type Agent = {
  id: string; name: string; role: string; system_prompt: string; model: string; fallback_model: string;
  tools: string[]; permissions: Record<string, boolean>; limits: Record<string, number>; builtin: number; enabled?: boolean;
  output?: string;
};

export type Task = {
  id: string; run_id: string; title: string; description: string; agent_id: string; status: string;
  depends_on: string[]; attempts: number; result: string; logs: string; files_changed: string[];
  tokens: number; cost: number; order_index: number; source?: string; created_at?: string;
};

export type Approval = {
  id: string; run_id: string; kind: string; payload: any; status: string; created_at: string;
};

export type TestResult = { id: string; run_id?: string; task_id?: string; command: string; passed: number; output: string; created_at: string };

export type AgentMessage = {
  id: string; project_id: string; run_id: string; from_agent: string; to_agent: string; content: string; created_at: string;
};

export type Run = {
  id: string; project_id: string; request: string; mode: string; status: string; stage: string;
  error: string; tokens: number; cost: number; created_at: string; updated_at: string;
  branch?: string; artifacts?: Record<string, string>; workflow_id?: string; workflow?: { id: string; name: string } | null;
  tasks?: Task[]; approvals?: Approval[]; tests?: TestResult[]; messages?: AgentMessage[];
  changes?: { id: string; path: string; diff: string }[];
  devices?: DeviceAction[];
};

export type DeviceAction = {
  id: string; device_id: string; device_name?: string; device_kind?: string;
  action: string; args: Record<string, unknown>; status: string; result: string;
  run_id?: string; created_at: string; delivered_at?: string;
};

export type Provider = {
  name: string; label: string; base_url: string; default_model: string; key_url: string;
  needs_key: boolean; supports_models: boolean; has_key: boolean; key_hint: string; is_default: boolean;
};

export type Settings = {
  provider: string; theme: string; max_parallel_agents: number; run_token_limit: number;
  run_cost_limit_usd: number; run_time_limit_minutes: number; require_command_approval: boolean | null;
  sandbox: boolean; default_agent_model: string; admin_model_for_all: boolean; demo_mode: boolean; test_command: string; dev_command?: string;
  max_task_retries: number; device_wait_seconds?: number;
  auto_route?: boolean; route_cheap_model?: string; route_strong_model?: string; route_private_model?: string;
  privacy_mode?: boolean; network_allow_list?: string[]; language?: string; team_name?: string;
  allow_signup?: boolean;
  docker_available?: boolean; providers?: string[];
};

export type WsEvent = { type: string; payload: any; run_id?: string; channel?: string };

export type Memory = { id: string; project_id: string; kind: string; content: string; created_at: string };

export type WorkflowNode = {
  id: string; title: string; type: "agent" | "approval"; agent_id: string; description: string;
  depends_on: string[]; repeat: number; x: number; y: number;
};

export type Workflow = {
  id: string; name: string; description: string; graph: { nodes: WorkflowNode[] };
  builtin: number; node_count: number; created_at?: string; updated_at?: string;
};

export type Template = { id: string; name: string; description: string; graph: { nodes: WorkflowNode[] } };

export type Prompt = { id: string; title: string; body: string; tags: string; builtin: number; created_at: string };

export type DocumentRow = { id: string; project_id: string; name: string; content?: string; chars?: number; created_at: string };

export type SystemInfo = {
  ok: boolean; name: string; version: string; started_at: string; uptime_seconds: number;
  python: string; platform: string; data_dir: string; db_size_bytes: number;
  counts: {
    projects: number; workspaces: number; runs: number; active_runs: number; tasks: number;
    agents: number; users: number; teams: number; pending_approvals: number; unread_notifications: number;
  };
  providers_ready: string[]; demo_mode: boolean; provider: string; auth_required: boolean;
  docker_available: boolean; require_command_approval: boolean | null;
};

export type PlanInfo = {
  name: string; label: string; price_usd: number;
  projects: number | null; members: number | null; runs_per_month: number | null;
  tokens_per_month: number | null; storage_mb?: number | null; automation: boolean; autonomous: boolean;
};

export type MyProvider = {
  name: string; label: string; base_url: string; key_url: string; needs_key: boolean;
  has_key: boolean; key_hint: string;
};

export type StorageInfo = {
  private_folder_bytes: number; team_id: string; plan: string; limit_mb: number | null;
  total_bytes: number; project_bytes: number; user_bytes: number; team_bytes: number;
  percent: number | null; projects: { id: string; name: string; bytes: number }[];
  accounts: { id: string; username: string; bytes: number }[];
};

export type IntegrationField = {
  key: string; label: string; secret?: boolean; required?: boolean; placeholder?: string;
  value: string; has_value: boolean;
};

export type IntegrationApp = {
  name: string; label: string; kind: string; help: string; docs: string;
  fields: IntegrationField[]; connected: boolean; notify_runs: boolean;
};

export type DeviceRow = {
  id: string; name: string; kind: string; allowed: boolean; last_seen: string; created_at: string; token?: string;
};

export type TeamPlan = {
  team: { id: string; name: string };
  plan: PlanInfo;
  usage: {
    projects: number; members: number; runs_this_month: number;
    tokens_this_month: number; cost_this_month: number; month_start: string;
  };
  plans: PlanInfo[];
  trial_ends_at?: string;
  trial_days_left?: number;
  warnings?: { kind: string; percent: number; message: string }[];
};

export type ProjectStats = {
  project_id: string; name: string; path: string; files: number;
  tasks: { total: number; done: number; failed: number; open: number };
  last_run: { id: string; request: string; status: string; error: string; created_at: string; updated_at: string } | null;
  last_test: { id: string; run_id: string; task_id?: string; command: string; passed: boolean; output_tail: string; created_at: string } | null;
};

export type ActivityItem = {
  id: string; kind: string; status: string; title: string; detail: string;
  project_id: string; run_id?: string; created_at: string;
};
