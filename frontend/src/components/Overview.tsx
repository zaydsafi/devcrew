import { useEffect, useState } from "react";
import { get, put, timeAgo, STATUS_STYLE } from "../api";
import type { ActivityItem, Agent, Project, ProjectStats, Settings, SystemInfo, TeamPlan, Workspace } from "../types";
import { IconByName } from "./Icons";
import { Card, Notice } from "./ui";

type UsageSummary = {
  totals: { calls: number; tokens: number; cost: number };
  runs: { total: number; done: number; failed: number; success_rate: number; avg_seconds: number };
  tasks: { total: number; done: number; failed: number };
};

type Props = {
  user?: { username: string; role: string } | null;
  project: Project | null;
  projects: Project[];
  workspaces: Workspace[];
  agents: Agent[];
  settings: Settings | null;
  system: SystemInfo | null;
  onNavigate: (tab: "workspace" | "chat" | "board" | "team" | "runs" | "usage" | "tools" | "automation" | "settings" | "help") => void;
  onSelectProject: (project: Project) => void;
  onProjectsChanged: () => Promise<unknown>;
};

function bytes(value: number): string {
  if (!value) return "0 B";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function uptime(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
  return `${Math.floor(seconds / 86400)}d ${Math.floor((seconds % 86400) / 3600)}h`;
}

function Stat({ icon, label, value, note }: { icon: string; label: string; value: string; note?: string }) {
  return (
    <div className="card p-4 flex items-start gap-3">
      <span className="fb-stat-icon"><IconByName name={icon} size={16} /></span>
      <div className="min-w-0">
        <div className="text-[11px] uppercase tracking-wide text-muted font-semibold">{label}</div>
        <div className="text-xl font-bold leading-tight truncate">{value}</div>
        {note && <div className="text-[11px] text-muted truncate">{note}</div>}
      </div>
    </div>
  );
}

function Row({ label, value, tone }: { label: string; value: string; tone?: "ok" | "warn" | "bad" }) {
  const color = tone === "ok" ? "text-ok" : tone === "warn" ? "text-warn" : tone === "bad" ? "text-bad" : "";
  return (
    <div className="flex items-center justify-between gap-3 border-t border-default py-1.5 text-xs first:border-t-0">
      <span className="text-muted">{label}</span>
      <span className={`font-medium text-right break-all ${color}`}>{value}</span>
    </div>
  );
}

function limitText(value: number | null): string {
  return value === null ? "no limit" : value.toLocaleString();
}

function activityTone(item: ActivityItem): "ok" | "warn" | "bad" {
  if (item.status === "done" || item.status === "approved" || item.status === "ok") return "ok";
  if (item.status === "failed" || item.status === "bad" || item.status === "error") return "bad";
  return "warn";
}

export default function Overview({ user, project, projects, workspaces, agents, settings, system, onNavigate, onSelectProject, onProjectsChanged }: Props) {
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [activity, setActivity] = useState<ActivityItem[] | null>(null);
  const [stats, setStats] = useState<ProjectStats | null>(null);
  const [teamPlan, setTeamPlan] = useState<TeamPlan | null>(null);
  const [error, setError] = useState("");
  const [archived, setArchived] = useState<Project[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [archiveBusy, setArchiveBusy] = useState("");

  async function loadArchived() {
    try {
      setArchived(await get<Project[]>("/api/projects?archived=1"));
    } catch {
      setArchived([]);
    }
  }

  useEffect(() => { loadArchived(); }, []);

  async function setArchivedFlag(row: Project, value: boolean) {
    setArchiveBusy(row.id);
    try {
      await put(`/api/projects/${row.id}`, { archived: value });
      await onProjectsChanged();
      await loadArchived();
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setArchiveBusy("");
    }
  }

  useEffect(() => {
    get<TeamPlan>("/api/team/plan").then(setTeamPlan).catch(() => setTeamPlan(null));
  }, []);

  useEffect(() => {
    get<UsageSummary>("/api/usage/summary")
      .then(setUsage)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  useEffect(() => {
    const scope = project ? `?project_id=${project.id}&limit=14` : "?limit=14";
    get<{ items: ActivityItem[] }>(`/api/system/activity${scope}`)
      .then((data) => setActivity(data.items))
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [project?.id]);

  useEffect(() => {
    setStats(null);
    if (!project) return;
    get<ProjectStats>(`/api/system/project-stats?project_id=${project.id}`)
      .then(setStats)
      .catch(() => setStats(null));
  }, [project?.id]);

  const counts = system?.counts;
  const providerReady = Boolean(system?.providers_ready.length) || Boolean(settings?.demo_mode);
  const greeting = user?.username ? `Welcome back, ${user.username}` : "Welcome to DevCrew";

  return (
    <div className="flex-1 scroll">
      <div className="max-w-6xl mx-auto p-4 space-y-4">
        <section className="card p-5 fb-hero">
          <div className="flex flex-wrap items-start gap-4">
            <div className="min-w-0 flex-1">
              <div className="text-[11px] uppercase tracking-wide text-muted font-semibold">{settings?.team_name || "My team"}</div>
              <h1 className="text-xl font-bold tracking-tight mt-0.5">{greeting}</h1>
              <p className="text-xs text-muted mt-1 max-w-xl">
                Your agent team plans, codes, tests, reviews and documents. Pick a project or start a chat to give the team work.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-sm btn-primary" onClick={() => onNavigate("chat")}>
                <IconByName name="chat" size={13} /> Open chat
              </button>
              <button className="btn btn-sm" onClick={() => onNavigate("workspace")}>
                <IconByName name="workspace" size={13} /> Projects
              </button>
              <button className="btn btn-sm" onClick={() => onNavigate("settings")}>
                <IconByName name="settings" size={13} /> Settings
              </button>
            </div>
          </div>
        </section>

        {error && <Notice tone="bad">{error}</Notice>}

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Stat icon="folder" label="Projects" value={String(counts?.projects ?? projects.length)} note={`${counts?.workspaces ?? workspaces.length} workspace(s)`} />
          <Stat
            icon="runs"
            label="Runs"
            value={String(usage?.runs.total ?? counts?.runs ?? 0)}
            note={usage ? `${usage.runs.success_rate}% success · ${usage.runs.avg_seconds}s average` : "Loading usage…"}
          />
          <Stat icon="usage" label="Tokens" value={(usage?.totals.tokens ?? 0).toLocaleString()} note={(usage?.totals.calls ?? 0) + " model call(s)"} />
          <Stat icon="sparkles" label="Estimated cost" value={"$" + (usage?.totals.cost ?? 0).toFixed(4)} note="All runs and chats" />
        </div>

        <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
          <Card
            title="Recent activity"
            right={
              <button className="btn btn-sm" onClick={() => onNavigate("runs")}>
                <IconByName name="history" size={12} /> All runs
              </button>
            }
          >
            {activity === null && <div className="text-xs text-muted">Loading activity…</div>}
            {activity !== null && activity.length === 0 && (
              <div className="text-xs text-muted py-2">
                Nothing here yet. {project ? "Start a run in Chat or Workspace." : "Open a project to see its activity."}
              </div>
            )}
            <div className="space-y-1">
              {(activity || []).map((item) => (
                <div key={item.id} className="flex items-start gap-2 rounded-md px-2 py-1.5 hover:bg-[var(--panel-2)] min-w-0 overflow-hidden">
                  <span className={`mt-1.5 inline-block w-1.5 h-1.5 rounded-full shrink-0 ${activityTone(item) === "ok" ? "bg-[var(--ok)]" : activityTone(item) === "bad" ? "bg-[var(--bad)]" : "bg-[var(--warn)]"}`} />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-medium truncate" title={item.title}>{item.title}</div>
                    <div className="text-[11px] text-muted truncate">
                      <span className={STATUS_STYLE[item.status] || ""}>{item.kind}</span> · {item.detail}
                    </div>
                  </div>
                  <span className="text-[10px] text-muted shrink-0">{timeAgo(item.created_at)}</span>
                </div>
              ))}
            </div>
          </Card>

          <div className="space-y-4">
            {teamPlan && (
              <Card title="Plan and usage" right={<span className="badge">{teamPlan.plan.label}</span>}>
                <Row label="Members" value={`${teamPlan.usage.members} / ${limitText(teamPlan.plan.members)}`} />
                <Row label="Projects" value={`${teamPlan.usage.projects} / ${limitText(teamPlan.plan.projects)}`} />
                <Row label="Runs this month" value={`${teamPlan.usage.runs_this_month} / ${limitText(teamPlan.plan.runs_per_month)}`} />
                <Row label="Tokens this month" value={`${teamPlan.usage.tokens_this_month.toLocaleString()} / ${limitText(teamPlan.plan.tokens_per_month)}`} />
                {Boolean(teamPlan.trial_days_left) && (
                  <Row label="Pro trial" value={`${teamPlan.trial_days_left} day(s) left`} tone="warn" />
                )}
                {(teamPlan.warnings || []).map((warning) => (
                  <div key={warning.kind} className="text-[11px] text-warn mt-1">{warning.message}</div>
                ))}
                <div className="text-[10px] text-muted mt-2">Plan limits are set by an admin in Settings.</div>
              </Card>
            )}

            {project && (
              <Card title="Project stats" right={<span className="badge">{project.name}</span>}>
                {!stats && <div className="text-xs text-muted">Loading project stats…</div>}
                {stats && (
                  <>
                    <Row label="Files" value={stats.files.toLocaleString()} />
                    <Row label="Tasks" value={`${stats.tasks.done}/${stats.tasks.total} done`} tone={stats.tasks.failed ? "bad" : undefined} />
                    <Row
                      label="Last run"
                      value={stats.last_run ? `${stats.last_run.status.replace("_", " ")} · ${timeAgo(stats.last_run.created_at)}` : "no runs yet"}
                      tone={stats.last_run ? (stats.last_run.status === "done" ? "ok" : stats.last_run.status === "failed" ? "bad" : "warn") : undefined}
                    />
                    {stats.last_run && <div className="text-[11px] text-muted truncate" title={stats.last_run.request}>{stats.last_run.request}</div>}
                    <Row
                      label="Last test"
                      value={stats.last_test ? `${stats.last_test.passed ? "passed" : "failed"} · ${timeAgo(stats.last_test.created_at)}` : "no tests yet"}
                      tone={stats.last_test ? (stats.last_test.passed ? "ok" : "bad") : undefined}
                    />
                    {stats.last_test && <div className="text-[11px] text-muted truncate" title={stats.last_test.command}>{stats.last_test.command}</div>}
                  </>
                )}
              </Card>
            )}

            <Card title="Platform health" right={<span className={`badge ${system ? "text-ok" : "text-bad"}`}>{system ? "online" : "offline"}</span>}>
              {!system && <div className="text-xs text-muted">The backend did not answer. Start the app and reload.</div>}
              {system && (
                <>
                  <Row label="Backend" value={`v${system.version} · up ${uptime(system.uptime_seconds)}`} tone="ok" />
                  <Row label="Provider" value={settings?.demo_mode ? "demo mode" : providerReady ? `ready (${system.provider})` : "no key set"} tone={settings?.demo_mode ? "warn" : providerReady ? "ok" : "bad"} />
                  <Row label="Database" value={bytes(system.db_size_bytes)} />
                  <Row label="Active runs" value={String(system.counts.active_runs)} tone={system.counts.active_runs ? "warn" : undefined} />
                  <Row label="Waiting approvals" value={String(system.counts.pending_approvals)} tone={system.counts.pending_approvals ? "warn" : undefined} />
                  <Row label="Command sandbox" value={system.docker_available ? "Docker found" : "no Docker (approval on)"} tone={system.docker_available ? "ok" : "warn"} />
                  <Row label="Login" value={system.auth_required ? "required" : "local, no login"} />
                  <div className="text-[10px] text-muted mt-2 truncate" title={system.data_dir}>Data folder: {system.data_dir}</div>
                </>
              )}
            </Card>

            <Card title="Your agent team" right={<button className="btn btn-sm" onClick={() => onNavigate("team")}>Manage</button>}>
              <div className="flex flex-wrap gap-1.5">
                {agents.length === 0 && <div className="text-xs text-muted">No agents yet.</div>}
                {agents.map((agent) => (
                  <span key={agent.id} className="badge" title={agent.role}>{agent.name}</span>
                ))}
              </div>
            </Card>

            {project && (
              <Card title="Open project">
                <div className="text-sm font-semibold truncate">{project.name}</div>
                <div className="text-[11px] text-muted break-all">{project.path}</div>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {(projects.length > 1 ? projects.filter((p) => p.id !== project.id).slice(0, 3) : []).map((p) => (
                    <button key={p.id} className="btn btn-sm" onClick={() => onSelectProject(p)}>{p.name}</button>
                  ))}
                  <button className="btn btn-sm" onClick={() => onNavigate("board")}>Task board</button>
                  <button className="btn btn-sm" onClick={() => onNavigate("automation")}>Automation</button>
                </div>
              </Card>
            )}
          </div>
        </div>

        <Card
          title={`Projects (${projects.length})`}
          right={
            <button className="btn btn-sm" onClick={() => setShowArchived((value) => !value)}>
              {showArchived ? "Hide archived" : `Archived (${archived.length})`}
            </button>
          }
        >
          {projects.length === 0 && <div className="text-xs text-muted">No active project. Open one in Workspace.</div>}
          <div className="space-y-1">
            {projects.map((row) => (
              <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-1.5 first:border-t-0">
                <button className="font-semibold hover:underline truncate" onClick={() => onSelectProject(row)}>{row.name}</button>
                <span className="text-muted truncate max-w-[320px] font-normal" title={row.path}>{row.path}</span>
                <span className="text-muted ml-auto hidden sm:inline">{timeAgo(row.last_opened_at)}</span>
                <button className="btn btn-sm" disabled={archiveBusy === row.id} onClick={() => setArchivedFlag(row, true)}>Archive</button>
              </div>
            ))}
          </div>
          {showArchived && (
            <div className="border-t border-default mt-2 pt-2">
              <div className="text-xs font-semibold mb-1">Archived projects</div>
              {archived.length === 0 && <div className="text-xs text-muted">Nothing archived.</div>}
              {archived.map((row) => (
                <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs py-1">
                  <span className="font-semibold truncate">{row.name}</span>
                  <span className="badge">archived</span>
                  <span className="text-muted truncate max-w-[320px] font-normal" title={row.path}>{row.path}</span>
                  <button className="btn btn-sm ml-auto" disabled={archiveBusy === row.id} onClick={() => setArchivedFlag(row, false)}>Restore</button>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
