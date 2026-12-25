import { useEffect, useState } from "react";
import { del, get, post, put, timeAgo } from "../api";
import type { Agent, DocumentRow, Memory, Project, Provider, Settings } from "../types";
import { Card, Field, Notice } from "./ui";
import { IconByName } from "./Icons";
import { LANGUAGES } from "../i18n";
import TeamAccess from "./TeamAccess";
import MyAccount from "./MyAccount";
import Integrations from "./Integrations";
import LocalAI from "./LocalAI";

type UserRow = { id: string; username: string; role: string; team_id?: string; disabled?: boolean; created_at: string };
type AuditRow = { id: string; actor: string; action: string; target: string; status: number; created_at: string };
type TeamUsage = { projects: number; members: number; runs_this_month: number; tokens_this_month: number };
type TeamRow = { id: string; name: string; plan?: string; created_at: string; user_count: number; project_count: number; usage?: TeamUsage };
type PlanRow = { name: string; label: string; price_usd: number; projects: number | null; members: number | null; runs_per_month: number | null; tokens_per_month: number | null; automation: boolean; autonomous: boolean };
type PlatformData = {
  totals: { users: number; active_users: number; teams: number; projects: number; runs: number; runs_this_month: number; tokens: number; cost_usd: number };
  teams: TeamRow[];
  plans: PlanRow[];
};
type ProjectRow = { id: string; name: string; path: string; team_id?: string };

type Props = {
  project: Project | null;
  theme: string;
  onTheme: (theme: string) => void;
  onChanged: () => void;
};

export default function SettingsPanel({ project, theme, onTheme, onChanged }: Props) {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [keyStorage, setKeyStorage] = useState("");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [provider, setProvider] = useState("openrouter");
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [baseUrls, setBaseUrls] = useState<Record<string, string>>({});
  const [models, setModels] = useState<Record<string, { id: string; free: boolean }[]>>({});
  const [agentDraft, setAgentDraft] = useState<Record<string, { model: string; fallback_model: string }>>({});
  const [memories, setMemories] = useState<Memory[]>([]);
  const [memoryText, setMemoryText] = useState("");
  const [memoryKind, setMemoryKind] = useState("rule");
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [docName, setDocName] = useState("");
  const [docContent, setDocContent] = useState("");
  const [backupText, setBackupText] = useState("");
  const [message, setMessage] = useState<{ tone: "ok" | "bad" | "info"; text: string } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [allowText, setAllowText] = useState("");
  const [routeDraft, setRouteDraft] = useState({ cheap: "", strong: "", private: "" });
  const [authStatus, setAuthStatus] = useState<{ auth_required: boolean; user: { username: string; role: string; local?: boolean } | null } | null>(null);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [newUser, setNewUser] = useState({ username: "", password: "", role: "member", team_id: "" });
  const [teams, setTeams] = useState<TeamRow[]>([]);
  const [projectRows, setProjectRows] = useState<ProjectRow[]>([]);
  const [newTeam, setNewTeam] = useState("");
  const [platform, setPlatform] = useState<PlatformData | null>(null);
  const [plans, setPlans] = useState<PlanRow[]>([]);
  const [dataInfo, setDataInfo] = useState<{ data_dir: string; data_dir_source: string; db_size_bytes: number; platform: string } | null>(null);

  async function load() {
    try {
      const [s, p, a] = await Promise.all([
        get<Settings>("/api/settings"),
        get<{ providers: Provider[]; key_storage: string }>("/api/providers"),
        get<Agent[]>("/api/agents"),
      ]);
      setSettings(s);
      setProviders(p.providers);
      setKeyStorage(p.key_storage);
      setAgents(a);
      setProvider(s.provider);
      const draft: Record<string, { model: string; fallback_model: string }> = {};
      for (const agent of a) draft[agent.id] = { model: agent.model || "", fallback_model: agent.fallback_model || "" };
      setAgentDraft(draft);
      const urls: Record<string, string> = {};
      for (const item of p.providers) urls[item.name] = item.base_url || "";
      setBaseUrls(urls);
      setAllowText(((s.network_allow_list as string[] | undefined) || []).join("\n"));
      setRouteDraft({ cheap: s.route_cheap_model || "", strong: s.route_strong_model || "", private: s.route_private_model || "" });
      if (project) {
        setMemories(await get<Memory[]>(`/api/memories?project_id=${project.id}`));
        setDocuments(await get<DocumentRow[]>(`/api/documents?project_id=${project.id}`));
      }
      try {
        const status = await get<{ auth_required: boolean; user: { username: string; role: string; local?: boolean } | null }>("/api/auth/status");
        setAuthStatus(status);
        try {
          const teamRows = await get<TeamRow[]>("/api/teams");
          setTeams(teamRows);
          setNewUser((prev) => (prev.team_id ? prev : { ...prev, team_id: teamRows[0]?.id || "default" }));
        } catch {
          setTeams([]);
        }
        if (status.user && (status.user.role === "admin" || status.user.local)) {
          const [userRows, auditRows, projectsList, planRows, info] = await Promise.all([
            get<UserRow[]>("/api/users"), get<AuditRow[]>("/api/audit?limit=25"),
            get<ProjectRow[]>("/api/projects"), get<PlanRow[]>("/api/plans"),
            get<{ data_dir: string; data_dir_source: string; db_size_bytes: number; platform: string }>("/api/system/info"),
          ]);
          setUsers(userRows);
          setAudit(auditRows);
          setProjectRows(projectsList);
          setPlans(planRows);
          setDataInfo(info);
          try {
            setPlatform(await get<PlatformData>("/api/admin/platform"));
          } catch {
            setPlatform(null);
          }
        } else {
          setUsers([]);
          setAudit([]);
          setProjectRows([]);
        }
      } catch {
        setUsers([]);
        setAudit([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => { load(); }, [project?.id]);

  function note(tone: "ok" | "bad" | "info", text: string) {
    setMessage({ tone, text });
  }

  async function saveSettings(patch: Partial<Settings>, label = "Settings saved") {
    try {
      const updated = await put<Settings>("/api/settings", patch);
      setSettings((prev) => (prev ? { ...prev, ...updated } : updated));
      onChanged();
      note("ok", label);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function saveKey(name: string) {
    const key = (keys[name] || "").trim();
    if (!key) return;
    setBusy(`key-${name}`);
    try {
      await put(`/api/providers/${name}/key`, { key, base_url: baseUrls[name] || "" });
      setKeys((prev) => ({ ...prev, [name]: "" }));
      note("ok", `Key saved for ${name}. It is stored in ${keyStorage === "keychain" ? "the OS keychain" : "a protected local file"} and never in the database.`);
      await load();
      onChanged();
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function testProvider(name: string) {
    setBusy(`test-${name}`);
    try {
      const result = await post<{ ok: boolean; detail: string }>(`/api/providers/${name}/test`, { base_url: baseUrls[name] || "" });
      note("ok", result.detail);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function loadModels(name: string) {
    setBusy(`models-${name}`);
    try {
      const result = await get<{ models: { id: string; free: boolean }[] }>(`/api/providers/${name}/models`);
      setModels((prev) => ({ ...prev, [name]: result.models }));
      note("info", `${result.models.length} models loaded for ${name}.`);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function removeKey(name: string) {
    await del(`/api/providers/${name}/key`);
    await load();
    onChanged();
    note("ok", `Key removed for ${name}.`);
  }

  async function saveAgent(agentId: string) {
    const draft = agentDraft[agentId];
    try {
      await put(`/api/agents/${agentId}`, draft);
      onChanged();
      note("ok", `Model saved for ${agentId}.`);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function addMemory() {
    if (!project || !memoryText.trim()) return;
    await post("/api/memories", { project_id: project.id, kind: memoryKind, content: memoryText.trim() });
    setMemoryText("");
    setMemories(await get<Memory[]>(`/api/memories?project_id=${project.id}`));
  }

  async function deleteMemory(id: string) {
    await del(`/api/memories/${id}`);
    if (project) setMemories(await get<Memory[]>(`/api/memories?project_id=${project.id}`));
  }

  async function addDocument() {
    if (!project || !docName.trim() || !docContent.trim()) return;
    try {
      await post("/api/documents", { project_id: project.id, name: docName.trim(), content: docContent.trim() });
      setDocName("");
      setDocContent("");
      setDocuments(await get<DocumentRow[]>(`/api/documents?project_id=${project.id}`));
      note("ok", "Knowledge document added. Agents read the most relevant parts.");
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function deleteDocument(id: string) {
    await del(`/api/documents/${id}`);
    if (project) setDocuments(await get<DocumentRow[]>(`/api/documents?project_id=${project.id}`));
  }

  async function importBackup() {
    if (!backupText.trim()) return;
    try {
      const parsed = JSON.parse(backupText);
      const result = await post<{ restored: Record<string, number> }>("/api/backup/import", parsed);
      setBackupText("");
      await load();
      onChanged();
      note("ok", `Import done: ${JSON.stringify(result.restored)}`);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function saveRouting() {
    if (!settings) return;
    await saveSettings({
      auto_route: Boolean(settings.auto_route), privacy_mode: Boolean(settings.privacy_mode),
      route_cheap_model: routeDraft.cheap.trim(), route_strong_model: routeDraft.strong.trim(), route_private_model: routeDraft.private.trim(),
    }, "Model routing saved");
  }

  async function saveAllowList() {
    const hosts = allowText.split(/[\n,]+/).map((item) => item.trim()).filter(Boolean);
    await saveSettings({ network_allow_list: hosts }, hosts.length ? "Network allow list saved" : "Network allow list cleared (all hosts allowed)");
  }

  async function addUser() {
    if (!newUser.username.trim() || !newUser.password) return;
    try {
      await post("/api/users", { username: newUser.username.trim(), password: newUser.password, role: newUser.role, team_id: newUser.team_id || "default" });
      setNewUser({ username: "", password: "", role: "member", team_id: newUser.team_id });
      const [userRows, auditRows] = await Promise.all([get<UserRow[]>("/api/users"), get<AuditRow[]>("/api/audit?limit=25")]);
      setUsers(userRows);
      setAudit(auditRows);
      note("ok", "User added.");
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function toggleUser(row: UserRow) {
    try {
      await put(`/api/users/${row.id}`, { disabled: !row.disabled });
      setUsers(await get<UserRow[]>("/api/users"));
      note("ok", row.disabled ? `${row.username} can log in again.` : `${row.username} is switched off.`);
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function setTeamPlan(teamId: string, plan: string) {
    try {
      await put(`/api/teams/${teamId}`, { plan });
      const [teamRows, platformData] = await Promise.all([
        get<TeamRow[]>("/api/teams"), get<PlatformData>("/api/admin/platform"),
      ]);
      setTeams(teamRows);
      setPlatform(platformData);
      note("ok", `Plan changed to ${plan}.`);
      onChanged();
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function removeUser(id: string) {
    try {
      await del(`/api/users/${id}`);
      setUsers(await get<UserRow[]>("/api/users"));
      note("ok", "User removed.");
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function addTeam() {
    if (!newTeam.trim()) return;
    try {
      await post("/api/teams", { name: newTeam.trim() });
      setNewTeam("");
      setTeams(await get<TeamRow[]>("/api/teams"));
      note("ok", "Team created.");
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function removeTeam(id: string) {
    try {
      await del(`/api/teams/${id}`);
      setTeams(await get<TeamRow[]>("/api/teams"));
      note("ok", "Team removed.");
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  async function moveProject(projectId: string, teamId: string) {
    try {
      await put(`/api/projects/${projectId}`, { team_id: teamId });
      const [projectsList, teamRows] = await Promise.all([get<ProjectRow[]>("/api/projects"), get<TeamRow[]>("/api/teams")]);
      setProjectRows(projectsList);
      setTeams(teamRows);
      note("ok", "Project team saved.");
      onChanged();
    } catch (err) {
      note("bad", err instanceof Error ? err.message : String(err));
    }
  }

  if (!settings) return <div className="p-4"><Notice>Loading settings…</Notice></div>;

  const allModels = Object.values(models).flat().map((m) => m.id);
  const selected = providers.find((p) => p.name === provider);
  const limitText = (value: number | null) => (value === null ? "no limit" : value.toLocaleString());
  // Owner settings (commands, keys, limits) are for admins only. A member keeps theme and language.
  const isAdmin = Boolean(
    authStatus?.user?.role === "admin" || authStatus?.user?.local || (authStatus && !authStatus.auth_required),
  );

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-4xl mx-auto space-y-4">
        <h2 className="font-semibold">Settings</h2>
        {error && <Notice tone="bad">{error}</Notice>}
        {message && <Notice tone={message.tone}>{message.text}</Notice>}
        {authStatus?.user && !isAdmin && (
          <Notice tone="info">
            You are signed in as {authStatus.user.username} ({authStatus.user.role}). The owner keys, limits, commands
            and the allow list belong to the admin. You can add your own model keys, manage your storage and devices,
            and change your theme, your language, project memory and project knowledge.
          </Notice>
        )}

        <MyAccount onChanged={onChanged} />

        <LocalAI onChanged={load} />

        <Integrations />

        {isAdmin && (
        <Card title="Model provider">
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <Field label="Default provider" hint="Used when an agent has no model of its own.">
                <select
                  className="input"
                  value={provider}
                  onChange={(e) => { setProvider(e.target.value); saveSettings({ provider: e.target.value }, "Default provider saved"); }}
                >
                  {providers.map((p) => <option key={p.name} value={p.name}>{p.label}</option>)}
                </select>
              </Field>
              <div className="flex gap-1 flex-wrap mb-3">
                {providers.map((p) => (
                  <button key={p.name} className={`btn btn-sm ${provider === p.name ? "btn-primary" : ""}`} onClick={() => setProvider(p.name)}>
                    {p.label}{p.has_key ? <IconByName name="check" size={12} /> : null}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <Field label="What the app uses">
                <div className="text-xs space-y-1 panel-2 border border-default rounded-lg p-2">
                  <div>Key storage: <b>{keyStorage === "keychain" ? "OS keychain" : "local file (0600)"}</b></div>
                  <div>LiteLLM: <b>{settings.providers ? "checked in providers" : ""}</b>{" "}
                    <span className={providers.length ? "text-muted" : ""}>{settings.demo_mode ? " · Demo mode on" : ""}</span>
                  </div>
                  <div>Docker sandbox: <b>{settings.docker_available ? "available" : "not found; commands need approval"}</b></div>
                </div>
              </Field>
              <Field label="Demo mode" hint="Uses an offline fake model. No key, no network, no cost. Results are marked as demo output.">
                <button className={`btn btn-sm ${settings.demo_mode ? "btn-primary" : ""}`} onClick={() => saveSettings({ demo_mode: !settings.demo_mode }, settings.demo_mode ? "Demo mode off" : "Demo mode on")}>
                  {settings.demo_mode ? "Demo mode is ON" : "Turn demo mode on"}
                </button>
              </Field>
            </div>
          </div>

          {selected && (
            <div className="border-t border-default pt-3 mt-1">
              <div className="text-xs font-semibold mb-2">{selected.label}</div>
              <div className="flex flex-wrap items-start gap-2">
                <input
                  className="input mono flex-1 min-w-[220px]"
                  type="password"
                  placeholder={selected.has_key ? `Key saved (${selected.key_hint}). Paste a new key to replace it.` : "Paste API key"}
                  value={keys[provider] || ""}
                  onChange={(e) => setKeys((prev) => ({ ...prev, [provider]: e.target.value }))}
                  autoComplete="off"
                />
                <button className="btn btn-primary" disabled={!keys[provider]?.trim() || busy !== null} onClick={() => saveKey(provider)}>{busy === `key-${provider}` ? "Saving…" : "Save key"}</button>
                <button className="btn" disabled={busy !== null} onClick={() => testProvider(provider)}>{busy === `test-${provider}` ? "Testing…" : "Test"}</button>
                <button className="btn" disabled={busy !== null || !selected.supports_models} onClick={() => loadModels(provider)}>{busy === `models-${provider}` ? "Loading…" : "Load models"}</button>
                {selected.has_key && <button className="btn btn-bad" onClick={() => removeKey(provider)}>Remove key</button>}
              </div>
              {provider === "custom" && (
                <input className="input mono mt-2" placeholder="Base URL, e.g. http://localhost:8080/v1" value={baseUrls.custom || ""} onChange={(e) => setBaseUrls((prev) => ({ ...prev, custom: e.target.value }))} />
              )}
              {provider === "ollama" && <div className="text-xs text-muted mt-2">Ollama runs on your computer and needs no key. Default URL: {baseUrls.ollama}</div>}
              {selected.key_url && <div className="text-xs text-muted mt-2">Get a key: <a className="underline" href={selected.key_url} target="_blank" rel="noreferrer">{selected.key_url}</a></div>}
              {(models[provider]?.length || 0) > 0 && (
                <div className="mt-2 max-h-40 overflow-auto border border-default rounded-lg">
                  {models[provider].map((m) => (
                    <button key={m.id} className="w-full text-left px-2 py-1 text-xs mono flex justify-between gap-2 hover:bg-[var(--panel-2)]" onClick={() => saveSettings({ default_agent_model: m.id }, `Default model set to ${m.id}`)}>
                      <span className="break-all">{m.id}</span>{m.free && <span className="badge text-ok">free</span>}
                    </button>
                  ))}
                </div>
              )}
              <Field label="Default model for agents" hint="Click a model in the list above, or type an id. Leave empty to use the provider default.">
                <input className="input mono" list="known-models" value={settings.default_agent_model || ""} onChange={(e) => setSettings({ ...settings, default_agent_model: e.target.value })} onBlur={() => saveSettings({ default_agent_model: settings.default_agent_model || "" }, "Default model saved")} placeholder={selected.default_model} />
                <datalist id="known-models">{allModels.map((id) => <option key={id} value={id} />)}</datalist>
              </Field>
              <label className="flex items-center gap-2 text-xs mt-2">
                <input type="checkbox" checked={Boolean(settings.admin_model_for_all)} onChange={(e) => saveSettings({ admin_model_for_all: e.target.checked }, e.target.checked ? "Admin model applied to all users" : "Admin model no longer forced")} />
                <span>Apply this model to all users (optional, admin only)</span>
              </label>
            </div>
          )}
        </Card>
        )}

        {isAdmin && (
        <Card title="Advanced coding: limits and safety">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Parallel agents">
              <input className="input" type="number" min={1} max={10} value={settings.max_parallel_agents} onChange={(e) => setSettings({ ...settings, max_parallel_agents: Number(e.target.value) })} />
            </Field>
            <Field label="Token limit per run">
              <input className="input" type="number" min={1000} value={settings.run_token_limit} onChange={(e) => setSettings({ ...settings, run_token_limit: Number(e.target.value) })} />
            </Field>
            <Field label="Cost limit per run (USD)">
              <input className="input" type="number" min={0} step={0.1} value={settings.run_cost_limit_usd} onChange={(e) => setSettings({ ...settings, run_cost_limit_usd: Number(e.target.value) })} />
            </Field>
            <Field label="Time limit (minutes)">
              <input className="input" type="number" min={1} value={settings.run_time_limit_minutes} onChange={(e) => setSettings({ ...settings, run_time_limit_minutes: Number(e.target.value) })} />
            </Field>
            <Field label="Retries per failed task" hint="A failed coder task is retried this many times with the error output as feedback.">
              <input className="input" type="number" min={0} max={5} value={settings.max_task_retries} onChange={(e) => setSettings({ ...settings, max_task_retries: Number(e.target.value) })} />
            </Field>
            <Field label="Device wait (seconds)" hint="How long a run waits for an allowed phone or computer to answer a device action. 0 does not wait.">
              <input className="input" type="number" min={0} max={60} value={(settings as unknown as { device_wait_seconds?: number }).device_wait_seconds ?? 10} onChange={(e) => setSettings({ ...settings, device_wait_seconds: Number(e.target.value) } as typeof settings)} />
            </Field>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Command approval" hint="Docker is not available, so the safe default is to ask for every command.">
              <select className="input" value={settings.require_command_approval ? "always" : "never"} onChange={(e) => saveSettings({ require_command_approval: e.target.value === "always" }, "Command approval saved")}>
                <option value="always">Ask before every command</option>
                <option value="never">Run commands without asking</option>
              </select>
            </Field>
            <Field label="Test command" hint="Leave empty to detect pytest or npm test automatically.">
              <input className="input mono" placeholder="e.g. python -m pytest -q" value={settings.test_command || ""} onChange={(e) => setSettings({ ...settings, test_command: e.target.value })} />
            </Field>
          </div>
          <Field label="Live server command" hint="Used by the Live page. Leave empty to detect npm run dev, manage.py or a static file server. Use {port} for the port number.">
            <input className="input mono" placeholder="e.g. npm run dev" value={(settings as unknown as { dev_command?: string }).dev_command || ""} onChange={(e) => setSettings({ ...settings, dev_command: e.target.value } as typeof settings)} />
          </Field>
          <button className="btn btn-primary" onClick={() => saveSettings({ max_parallel_agents: settings.max_parallel_agents, run_token_limit: settings.run_token_limit, run_cost_limit_usd: settings.run_cost_limit_usd, run_time_limit_minutes: settings.run_time_limit_minutes, max_task_retries: settings.max_task_retries, test_command: settings.test_command, dev_command: (settings as unknown as { dev_command?: string }).dev_command || "", device_wait_seconds: (settings as unknown as { device_wait_seconds?: number }).device_wait_seconds ?? 10 })}>Save limits</button>
        </Card>
        )}

        {isAdmin && (
        <Card title="Models per agent">
          {(models && allModels.length > 0) && <datalist id="agent-models">{allModels.map((id) => <option key={id} value={id} />)}</datalist>}
          <div className="space-y-2">
            {agents.map((agent) => (
              <div key={agent.id} className="grid gap-2 md:grid-cols-[180px_1fr_1fr_auto] items-center">
                <div>
                  <div className="text-xs font-semibold">{agent.name}</div>
                  <div className="text-[11px] text-muted">{agent.role}</div>
                </div>
                <input className="input mono text-xs" list="agent-models" placeholder="Model (empty = default)" value={agentDraft[agent.id]?.model || ""} onChange={(e) => setAgentDraft({ ...agentDraft, [agent.id]: { ...agentDraft[agent.id], model: e.target.value } })} />
                <input className="input mono text-xs" list="agent-models" placeholder="Fallback model" value={agentDraft[agent.id]?.fallback_model || ""} onChange={(e) => setAgentDraft({ ...agentDraft, [agent.id]: { ...agentDraft[agent.id], fallback_model: e.target.value } })} />
                <button className="btn btn-sm" onClick={() => saveAgent(agent.id)}>Save</button>
              </div>
            ))}
          </div>
        </Card>
        )}

        {isAdmin && (
        <Card title="Automatic model routing">
          <p className="text-xs text-muted mb-2">
            When on, DevCrew picks a model by step: complex steps (plan, design, review, security, debug) use the strong model,
            simple steps (docs, tests, short code) use the cheap model. Privacy mode sends every step to the private model
            (for example a local Ollama model). Empty fields fall back to the agent or default model.
          </p>
          <div className="flex flex-wrap gap-2 mb-3">
            <button className={`btn btn-sm ${settings.auto_route ? "btn-primary" : ""}`} onClick={() => setSettings({ ...settings, auto_route: !settings.auto_route })}>
              {settings.auto_route ? "Auto routing is ON" : "Turn auto routing on"}
            </button>
            <button className={`btn btn-sm ${settings.privacy_mode ? "btn-primary" : ""}`} onClick={() => setSettings({ ...settings, privacy_mode: !settings.privacy_mode })}>
              {settings.privacy_mode ? "Privacy mode is ON" : "Turn privacy mode on"}
            </button>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Cheap / fast model" hint="Used for docs, tests and short code steps.">
              <input className="input mono text-xs" list="known-models" value={routeDraft.cheap} onChange={(e) => setRouteDraft({ ...routeDraft, cheap: e.target.value })} />
            </Field>
            <Field label="Strong model" hint="Used for plan, design, debug, review, security and conflict resolution.">
              <input className="input mono text-xs" list="known-models" value={routeDraft.strong} onChange={(e) => setRouteDraft({ ...routeDraft, strong: e.target.value })} />
            </Field>
            <Field label="Private model" hint="Used for every step when privacy mode is on. Example: ollama/llama3.1.">
              <input className="input mono text-xs" list="known-models" value={routeDraft.private} onChange={(e) => setRouteDraft({ ...routeDraft, private: e.target.value })} />
            </Field>
          </div>
          <button className="btn btn-primary btn-sm" onClick={saveRouting}>Save routing</button>
        </Card>
        )}

        {isAdmin && (
        <Card title="Network allow list">
          <p className="text-xs text-muted mb-2">Hosts that the web research, browser read and API test tools may contact. One host per line. A domain also allows its subdomains. Leave empty to allow all hosts.</p>
          <textarea className="input mono text-xs resize-y mb-2" rows={3} placeholder="example.com\ndocs.python.org" value={allowText} onChange={(e) => setAllowText(e.target.value)} />
          <button className="btn btn-sm btn-primary" onClick={saveAllowList}>Save allow list</button>
        </Card>
        )}

        <Card title="Project memory">
          <p className="text-xs text-muted mb-2">Rules and decisions are added to every agent prompt for this project.</p>
          {!project && <Notice>Open a project to use memory.</Notice>}
          {project && (
            <>
              <div className="flex flex-wrap gap-2 mb-3">
                <select className="input !w-auto" value={memoryKind} onChange={(e) => setMemoryKind(e.target.value)}>
                  <option value="rule">Rule</option>
                  <option value="decision">Decision</option>
                  <option value="note">Note</option>
                </select>
                <input className="input flex-1 min-w-[200px]" placeholder="e.g. Use pytest and keep functions small" value={memoryText} onChange={(e) => setMemoryText(e.target.value)} />
                <button className="btn btn-primary" disabled={!memoryText.trim()} onClick={addMemory}>Add</button>
              </div>
              {memories.length === 0 && <div className="text-xs text-muted">No memories yet.</div>}
              {memories.map((memory) => (
                <div key={memory.id} className="flex items-center gap-2 text-xs border-t border-default py-2">
                  <span className="badge">{memory.kind}</span>
                  <span className="flex-1 break-words">{memory.content}</span>
                  <span className="text-muted hidden sm:inline">{timeAgo(memory.created_at)}</span>
                  <button className="btn btn-sm" onClick={() => deleteMemory(memory.id)}>Delete</button>
                </div>
              ))}
            </>
          )}
        </Card>

        <Card title="Project knowledge">
          <p className="text-xs text-muted mb-2">Paste notes, an API description or a spec. Each run adds the most relevant parts to agent prompts as data.</p>
          {!project && <Notice>Open a project to add knowledge documents.</Notice>}
          {project && (
            <>
              <input className="input mb-2" placeholder="Document name, e.g. API notes.md" value={docName} onChange={(e) => setDocName(e.target.value)} />
              <textarea className="input text-xs resize-y mono mb-2" rows={3} placeholder="Paste the document text here" value={docContent} onChange={(e) => setDocContent(e.target.value)} />
              <button className="btn btn-primary btn-sm mb-3" disabled={!docName.trim() || !docContent.trim()} onClick={addDocument}>Add document</button>
              {documents.length === 0 && <div className="text-xs text-muted">No documents yet.</div>}
              {documents.map((doc) => (
                <div key={doc.id} className="flex items-center gap-2 text-xs border-t border-default py-2">
                  <span className="flex-1 break-words">{doc.name}</span>
                  <span className="text-muted">{doc.chars} chars</span>
                  <button className="btn btn-sm" onClick={() => deleteDocument(doc.id)}>Delete</button>
                </div>
              ))}
            </>
          )}
        </Card>

        {platform && plans.length > 0 && (
          <Card
            title="SaaS plans and platform"
            right={<span className={`badge ${settings.allow_signup ? "text-ok" : "text-warn"}`}>{settings.allow_signup ? "sign-ups open" : "sign-ups closed"}</span>}
          >
            <p className="text-xs text-muted mb-2">
              Each team is a tenant with its own projects, members and plan. A plan limits projects, members, runs and tokens each month. Payments happen outside the app; an admin assigns the plan here.
            </p>
            <div className="grid gap-2 grid-cols-2 sm:grid-cols-4 mb-3">
              <div className="panel-2 border border-default rounded-lg p-2">
                <div className="text-[10px] uppercase tracking-wide text-muted font-semibold">Users</div>
                <div className="text-lg font-bold leading-tight">{platform.totals.active_users}<span className="text-muted text-xs"> / {platform.totals.users}</span></div>
              </div>
              <div className="panel-2 border border-default rounded-lg p-2">
                <div className="text-[10px] uppercase tracking-wide text-muted font-semibold">Teams</div>
                <div className="text-lg font-bold leading-tight">{platform.totals.teams}</div>
              </div>
              <div className="panel-2 border border-default rounded-lg p-2">
                <div className="text-[10px] uppercase tracking-wide text-muted font-semibold">Runs this month</div>
                <div className="text-lg font-bold leading-tight">{platform.totals.runs_this_month}</div>
              </div>
              <div className="panel-2 border border-default rounded-lg p-2">
                <div className="text-[10px] uppercase tracking-wide text-muted font-semibold">Tokens all time</div>
                <div className="text-lg font-bold leading-tight">{platform.totals.tokens.toLocaleString()}</div>
              </div>
            </div>
            <Field label="Public sign-up" hint="When on, the login screen shows Create account. Each new account gets its own team on the Free plan.">
              <button
                className={`btn btn-sm ${settings.allow_signup ? "btn-primary" : ""}`}
                onClick={() => saveSettings({ allow_signup: !settings.allow_signup }, settings.allow_signup ? "Sign-ups closed" : "Sign-ups open")}
              >
                {settings.allow_signup ? "Sign-ups are OPEN" : "Sign-ups are CLOSED"}
              </button>
            </Field>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 mt-2">
              {plans.map((plan) => (
                <div key={plan.name} className="panel-2 border border-default rounded-lg p-2 text-xs">
                  <div className="font-semibold">{plan.label} <span className="text-muted font-normal">${plan.price_usd}/mo</span></div>
                  <div className="text-muted">{limitText(plan.projects)} projects</div>
                  <div className="text-muted">{limitText(plan.members)} members</div>
                  <div className="text-muted">{limitText(plan.runs_per_month)} runs/month</div>
                  <div className="text-muted">{plan.automation ? "automation on" : "no automation"}</div>
                </div>
              ))}
            </div>
          </Card>
        )}

        <TeamAccess
          isAdmin={Boolean(authStatus?.user?.role === "admin" || authStatus?.user?.local)}
          local={Boolean(authStatus && authStatus.user?.local === true)}
        />

        <Card title="Users and access">
          <p className="text-xs text-muted mb-2">
            {authStatus?.auth_required
              ? "Login is on because the server listens on a network address or DEVCREW_AUTH=1. Members and viewers see only the projects of their own team; admins see all teams."
              : "Login is off on this local address. It turns on automatically when the server listens on a network address (for example 0.0.0.0 for phone access) or when DEVCREW_AUTH=1."}
            {" "}Roles: admin (everything, all teams), member (runs and edits in their team), viewer (read only in their team).
          </p>
          {authStatus?.user && (
            <div className="text-xs mb-2">Current user: <b>{authStatus.user.username}</b> ({authStatus.user.role}){authStatus.user.local ? " — local mode" : ""}</div>
          )}
          {(authStatus?.user?.role === "admin" || authStatus?.user?.local) && (
            <>
              <div className="grid gap-2 md:grid-cols-[1fr_1fr_120px_1fr_auto] items-end mb-3">
                <Field label="User name"><input className="input" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} autoComplete="off" /></Field>
                <Field label="Password (8+ characters)"><input className="input" type="password" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} autoComplete="new-password" /></Field>
                <Field label="Role">
                  <select className="input" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
                    <option value="member">member</option>
                    <option value="admin">admin</option>
                    <option value="viewer">viewer</option>
                  </select>
                </Field>
                <Field label="Team">
                  <select className="input" value={newUser.team_id || teams[0]?.id || "default"} onChange={(e) => setNewUser({ ...newUser, team_id: e.target.value })}>
                    {teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                  </select>
                </Field>
                <button className="btn btn-sm btn-primary mb-3" disabled={!newUser.username.trim() || newUser.password.length < 8} onClick={addUser}>Add user</button>
              </div>
              {users.length === 0 && <div className="text-xs text-muted mb-2">No accounts yet. The first account you create here or on the login screen becomes an admin.</div>}
              {users.map((row) => (
                <div key={row.id} className="flex items-center gap-2 text-xs border-t border-default py-2">
                  <span className="font-semibold">{row.username}</span>
                  <span className="badge">{row.role}</span>
                  {row.disabled ? <span className="badge text-bad">off</span> : null}
                  <span className="text-muted">{teams.find((team) => team.id === (row.team_id || "default"))?.name || row.team_id || "My team"}</span>
                  <span className="text-muted ml-auto hidden sm:inline">{timeAgo(row.created_at)}</span>
                  <button className="btn btn-sm" onClick={() => toggleUser(row)}>{row.disabled ? "Turn on" : "Turn off"}</button>
                  <button className="btn btn-sm btn-bad" onClick={() => removeUser(row.id)}>Delete</button>
                </div>
              ))}
            </>
          )}
          {(authStatus?.user?.role === "admin" || authStatus?.user?.local) && (
            <div className="border-t border-default mt-3 pt-3">
              <div className="text-xs font-semibold mb-2">Teams (shared project spaces)</div>
              <div className="flex flex-wrap gap-2 mb-3">
                <input className="input flex-1 min-w-[180px]" placeholder="New team name" value={newTeam} onChange={(e) => setNewTeam(e.target.value)} />
                <button className="btn btn-sm btn-primary" disabled={!newTeam.trim()} onClick={addTeam}>Create team</button>
              </div>
              {teams.map((team) => (
                <div key={team.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-2">
                  <span className="font-semibold">{team.name}</span>
                  {team.id === "default" && <span className="badge">default</span>}
                  <span className="text-muted">{team.project_count} project(s) · {team.user_count} user(s) · {team.usage?.runs_this_month ?? 0} run(s) this month</span>
                  <select
                    className="input !w-auto ml-auto text-xs"
                    value={team.plan || "free"}
                    onChange={(e) => setTeamPlan(team.id, e.target.value)}
                    aria-label={`Plan for ${team.name}`}
                  >
                    {plans.map((plan) => <option key={plan.name} value={plan.name}>{plan.label} (${plan.price_usd}/mo)</option>)}
                  </select>
                  {team.id !== "default" && <button className="btn btn-sm btn-bad" onClick={() => removeTeam(team.id)}>Delete</button>}
                </div>
              ))}
              {projectRows.length > 0 && (
                <div className="mt-3">
                  <div className="text-xs font-semibold mb-2">Project teams</div>
                  {projectRows.map((row) => (
                    <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-2">
                      <span className="font-semibold">{row.name}</span>
                      <span className="text-muted mono truncate max-w-[200px]" title={row.path}>{row.path}</span>
                      <select className="input !w-auto ml-auto text-xs" value={row.team_id || "default"} onChange={(e) => moveProject(row.id, e.target.value)} aria-label={`Team for ${row.name}`}>
                        {teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
          {authStatus?.user && authStatus.user.role === "admin" && (
            <div className="border-t border-default mt-3 pt-3">
              <div className="text-xs font-semibold mb-2">Audit log (latest 25 changes)</div>
              {audit.length === 0 && <div className="text-xs text-muted">No entries yet.</div>}
              {audit.map((row) => (
                <div key={row.id} className="text-[11px] border-t border-default py-1 flex flex-wrap gap-2">
                  <span className="text-muted">{row.created_at}</span>
                  <span className="font-semibold">{row.actor}</span>
                  <span className="mono">{row.action}</span>
                  <span className={`ml-auto ${row.status >= 400 ? "text-bad" : "text-muted"}`}>{row.status}</span>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card title="Appearance and backup">
          <div className="flex flex-wrap gap-2 items-center">
            <button className={`btn btn-sm ${theme === "dark" ? "btn-primary" : ""}`} onClick={() => onTheme("dark")}>Dark</button>
            <button className={`btn btn-sm ${theme === "light" ? "btn-primary" : ""}`} onClick={() => onTheme("light")}>Light</button>
            <select className="input !w-auto text-xs" value={settings.language || "en"} onChange={(e) => saveSettings({ language: e.target.value }, "Language saved")} aria-label="Language">
              {LANGUAGES.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
            <a className="btn btn-sm ml-auto" href="/api/backup/export" target="_blank" rel="noreferrer">Export settings and projects (no keys)</a>
          </div>
          {isAdmin && (
            <>
              <Field label="Team name" hint="Shown in settings and backups. All accounts share the same workspace.">
                <input className="input" value={settings.team_name || ""} onChange={(e) => setSettings({ ...settings, team_name: e.target.value })} onBlur={() => saveSettings({ team_name: settings.team_name || "" }, "Team name saved")} />
              </Field>
              <div className="border-t border-default mt-3 pt-3">
                <Field
                  label="Data folder"
                  hint="The browser app and the desktop installer app use this same folder, so accounts, keys, settings and projects are shared. Set DEVCREW_HOME before start to change it."
                >
                  <div className="flex gap-2 items-center">
                    <input className="input mono text-xs" readOnly value={dataInfo?.data_dir || ""} />
                    <button
                      type="button"
                      className="btn btn-sm shrink-0"
                      disabled={!dataInfo?.data_dir}
                      onClick={() => {
                        if (!dataInfo?.data_dir) return;
                        navigator.clipboard?.writeText(dataInfo.data_dir);
                        note("ok", "Data folder path copied.");
                      }}
                    >Copy</button>
                  </div>
                </Field>
                {dataInfo && (
                  <div className="text-[11px] text-muted mt-1">
                    {dataInfo.data_dir_source} · {dataInfo.platform} · database {Math.max(1, Math.round(dataInfo.db_size_bytes / 1024))} KB
                  </div>
                )}
              </div>
              <div className="border-t border-default mt-3 pt-3">
                <Field label="Restore from a backup" hint="Paste the text of an exported file. Settings, memories, custom agents and workflows are merged; existing items are kept.">
                  <textarea className="input mono text-xs resize-y" rows={3} placeholder='{"settings": {...}, "agents": [...], "workflows": [...]}' value={backupText} onChange={(e) => setBackupText(e.target.value)} />
                </Field>
                <button className="btn btn-sm btn-primary" disabled={!backupText.trim()} onClick={importBackup}>Import backup</button>
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
