import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { get, post, put, wsUrl, STATUS_STYLE } from "./api";
import type { Agent, Approval, Project, Provider, Run, Settings, SystemInfo, Workspace, WsEvent } from "./types";
import Sidebar, { type TreeEntry } from "./components/Sidebar";
import ChatPanel from "./components/ChatPanel";
import AgentCards from "./components/AgentCards";
import WorkingProcess from "./components/WorkingProcess";
import CodePanel from "./components/CodePanel";
import LogPanel from "./components/LogPanel";
import Approvals from "./components/Approvals";
import Onboarding from "./components/Onboarding";
import TaskBoard from "./components/TaskBoard";
import Runs from "./components/Runs";
import Compare from "./components/Compare";
import Usage from "./components/Usage";
import SettingsPanel from "./components/Settings";
import Team from "./components/Team";
import Tools from "./components/Tools";
import Automation from "./components/Automation";
import HelpPanel from "./components/HelpPanel";
import Artifacts from "./components/Artifacts";
import Overview from "./components/Overview";
import PreviewPane from "./components/PreviewPane";
import LiveView from "./components/LiveView";
import SaaSAdmin from "./components/SaaSAdmin";
import CommandPalette, { type CommandItem } from "./components/CommandPalette";
import AuthScreen, { type AuthStatus } from "./components/AuthScreen";
import { t } from "./i18n";
import { isTypingTarget } from "./shortcuts";
import { IconByName } from "./components/Icons";

type Tab = "overview" | "workspace" | "live" | "chat" | "board" | "team" | "runs" | "compare" | "usage" | "tools" | "automation" | "settings" | "preview" | "artifacts" | "admin" | "help";
export type LogLine = { id: number; level: string; text: string; time: string };
type NotificationRow = { id: string; project_id: string; level: string; message: string; read: number; created_at: string };

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: "overview", label: "Overview", icon: "dashboard" },
  { id: "workspace", label: "Workspace", icon: "workspace" },
  { id: "live", label: "Live", icon: "monitor" },
  { id: "chat", label: "Chat", icon: "chat" },
  { id: "board", label: "Task board", icon: "board" },
  { id: "team", label: "Team", icon: "team" },
  { id: "runs", label: "Runs", icon: "runs" },
  { id: "compare", label: "Compare", icon: "compare" },
  { id: "usage", label: "Usage", icon: "usage" },
  { id: "tools", label: "Tools", icon: "tools" },
  { id: "automation", label: "Automation", icon: "automation" },
  { id: "settings", label: "Settings", icon: "settings" },
  { id: "preview", label: "Preview", icon: "monitor" },
  { id: "artifacts", label: "Artifacts", icon: "archive" },
  { id: "admin", label: "SaaS admin", icon: "dashboard" },
  { id: "help", label: "Help", icon: "help" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("workspace");
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [notifications, setNotifications] = useState<NotificationRow[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tree, setTree] = useState<TreeEntry[]>([]);
  const [file, setFile] = useState<{ path: string; content: string } | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [pending, setPending] = useState<Approval[]>([]);
  const [logs, setLogs] = useState<LogLine[]>([]);
  const [streams, setStreams] = useState<Record<string, string>>({});
  const [toast, setToast] = useState("");
  const [fatal, setFatal] = useState("");
  const [boardTick, setBoardTick] = useState(0);
  const [recentRuns, setRecentRuns] = useState<Run[]>([]);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [systemInfo, setSystemInfo] = useState<SystemInfo | null>(null);
  const [projectQuery, setProjectQuery] = useState("");
  const [navOpen, setNavOpen] = useState(false);
  const [desktop, setDesktop] = useState(() => window.matchMedia("(min-width: 768px)").matches);
  const [collapsed, setCollapsed] = useState(() => window.localStorage.getItem("devcrew.nav") === "collapsed");

  const runIdRef = useRef<string | null>(null);
  const refreshTimer = useRef<number | null>(null);
  const logId = useRef(0);
  const projectRef = useRef<Project | null>(null);
  projectRef.current = project;

  const theme = settings?.theme === "light" ? "light" : "dark";
  const lang = settings?.language || "en";
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  // The collapse control is for desktop only. On phones the drawer always shows full labels.
  useEffect(() => {
    const media = window.matchMedia("(min-width: 768px)");
    const onChange = () => setDesktop(media.matches);
    media.addEventListener("change", onChange);
    onChange();
    return () => media.removeEventListener("change", onChange);
  }, []);

  function toggleNav() {
    setCollapsed((prev) => {
      const next = !prev;
      window.localStorage.setItem("devcrew.nav", next ? "collapsed" : "open");
      return next;
    });
  }

  const addLog = useCallback((level: string, text: string) => {
    const time = new Date().toLocaleTimeString([], { hour12: false });
    logId.current += 1;
    setLogs((prev) => [...prev.slice(-400), { id: logId.current, level, text, time }]);
  }, []);

  const flash = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast(""), 3500);
  }, []);

  const loadProjects = useCallback(async () => {
    const list = await get<Project[]>("/api/projects");
    setProjects(list);
    return list;
  }, []);

  const loadWorkspaces = useCallback(async () => {
    try {
      setWorkspaces(await get<Workspace[]>("/api/workspaces"));
    } catch {
      /* not logged in yet */
    }
  }, []);

  const loadAgents = useCallback(async () => setAgents(await get<Agent[]>("/api/agents")), []);
  const loadProviders = useCallback(async () => setProviders((await get<{ providers: Provider[] }>("/api/providers")).providers), []);
  const loadNotifications = useCallback(async () => {
    try {
      setNotifications(await get<NotificationRow[]>("/api/notifications?unread_only=1"));
    } catch {
      /* not logged in yet */
    }
  }, []);

  const loadTree = useCallback(async (projectId?: string) => {
    const id = projectId || projectRef.current?.id;
    if (!id) return;
    try {
      setTree(await get<TreeEntry[]>(`/api/projects/${id}/tree`));
    } catch {
      setTree([]);
    }
  }, []);

  const loadRecentRuns = useCallback(async (projectId?: string) => {
    const id = projectId || projectRef.current?.id;
    if (!id) return;
    try {
      const runs = await get<Run[]>(`/api/runs?project_id=${id}`);
      setRecentRuns(runs.slice(0, 8));
    } catch {
      /* ignore */
    }
  }, []);

  const refreshRun = useCallback(async () => {
    const id = runIdRef.current;
    if (!id) return;
    try {
      setRun(await get<Run>(`/api/runs/${id}`));
    } catch {
      /* the run may have been removed */
    }
  }, []);

  const refreshApprovals = useCallback(async () => {
    try {
      setPending(await get<Approval[]>("/api/approvals?status=pending"));
      const id = runIdRef.current;
      if (id) {
        const current = await get<Run>(`/api/runs/${id}`);
        setRun(current);
      }
    } catch {
      /* ignore */
    }
  }, []);

  const scheduleRefresh = useCallback(() => {
    if (refreshTimer.current) window.clearTimeout(refreshTimer.current);
    refreshTimer.current = window.setTimeout(() => {
      refreshRun();
      refreshApprovals();
      loadTree();
      loadRecentRuns();
    }, 120);
  }, [refreshRun, refreshApprovals, loadTree, loadRecentRuns]);

  async function loadAll() {
    try {
      const status = await get<AuthStatus>("/api/auth/status");
      setAuthStatus(status);
      if (status.login_required) {
        setFatal("");
        return;
      }
      const [s, list] = await Promise.all([get<Settings>("/api/settings"), loadProjects(), loadWorkspaces(), loadAgents(), loadProviders()]);
      setSettings(s);
      setFatal("");
      loadNotifications();
      const savedId = window.localStorage.getItem("devcrew.project");
      const chosen = list.find((p) => p.id === savedId) || null;
      if (chosen) await selectProject(chosen);
    } catch (err) {
      setFatal(err instanceof Error ? err.message : String(err));
    }
  }

  // First load: check login, then load settings and projects.
  useEffect(() => {
    loadAll();
  }, []);

  // Platform health for the status light and the Overview page. Poll every 60s.
  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const info = await get<SystemInfo>("/api/system/info");
        if (active) setSystemInfo(info);
      } catch {
        if (active) setSystemInfo(null);
      }
    };
    load();
    const timer = window.setInterval(load, 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  async function logout() {
    try {
      await post("/api/auth/logout");
    } catch {
      /* ignore */
    }
    setNotifOpen(false);
    setNotifications([]);
    await loadAll();
  }

  async function markAllRead() {
    try {
      await post("/api/notifications/read-all");
      setNotifications([]);
    } catch {
      /* ignore */
    }
  }

  // Keyboard shortcuts: Alt+1..9 switches tabs, Ctrl+K opens the command palette,
  // ? opens Help, Ctrl+Shift+L toggles theme.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && !event.shiftKey && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      if (event.altKey && !event.ctrlKey && !event.metaKey && event.key >= "1" && event.key <= "9") {
        const item = TABS[Number(event.key) - 1];
        if (item) {
          event.preventDefault();
          setTab(item.id);
        }
        return;
      }
      if (event.key === "Escape") {
        setNotifOpen(false);
        return;
      }
      if (isTypingTarget(event.target)) return;
      if (event.key === "?") {
        event.preventDefault();
        setTab("help");
      }
      if (event.ctrlKey && event.shiftKey && event.key.toLowerCase() === "l") {
        event.preventDefault();
        changeTheme(theme === "dark" ? "light" : "dark");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [theme]);

  function handleEvent(event: WsEvent) {
    if (event.type === "ping") return;
    const payload = event.payload || {};
    if (event.type === "notification") {
      flash(payload.message || "New notification");
      loadNotifications();
      return;
    }
    if (event.type === "log") {
      addLog(payload.level || "info", payload.message || "");
      return;
    }
    if (event.type === "agent.text") {
      const agentId = payload.agent_id || "chat";
      if (agentId === "chat") {
        setStreams((prev) => ({ ...prev, chat: payload.done ? "" : (prev.chat || "") + (payload.delta || "") }));
      } else {
        addLog("info", `${agentId}: ${(payload.delta || "").slice(0, 200)}`);
      }
      return;
    }
    if (event.type === "tests.result") {
      addLog(payload.passed ? "info" : "warn", `Tests ${payload.passed ? "passed" : "failed"}: ${payload.command}`);
    }
    if (event.type === "approval.request") {
      addLog("warn", `Approval needed: ${payload.kind}`);
    }
    if (event.type === "file.change") {
      addLog("info", `Files changed: ${(payload.files || []).join(", ")}`);
    }
    if (event.type === "run.status" && payload.run_id && runIdRef.current === payload.run_id) {
      addLog(payload.status === "failed" ? "error" : "info", `Run status: ${payload.status}${payload.error ? " — " + payload.error : ""}`);
    }
    if (event.type === "agent.message") {
      setBoardTick((tick) => tick + 1);
      if (payload.from_agent === "user") addLog("info", `Correction sent to ${payload.to_agent === "*" ? "all agents" : payload.to_agent}`);
    }
    scheduleRefresh();
  }

  // WebSocket per project
  useEffect(() => {
    if (!project) return;
    let closed = false;
    let socket: WebSocket | null = null;
    let retry: number | null = null;

    const connect = () => {
      socket = new WebSocket(wsUrl(project.id));
      socket.onmessage = (message) => {
        try {
          handleEvent(JSON.parse(message.data) as WsEvent);
        } catch {
          /* ignore bad frames */
        }
      };
      socket.onclose = (event) => {
        if (event.code === 4401) {
          loadAll();
          return;
        }
        if (!closed) retry = window.setTimeout(connect, 2000);
      };
    };
    connect();
    return () => {
      closed = true;
      if (retry) window.clearTimeout(retry);
      socket?.close();
    };
  }, [project?.id]);

  async function selectProject(next: Project) {
    setProject(next);
    window.localStorage.setItem("devcrew.project", next.id);
    setFile(null);
    setLogs([]);
    setRun(null);
    runIdRef.current = null;
    setPending([]);
    setTree([]);
    setTab("workspace");
    setNavOpen(false);
    setRecentRuns([]);
    loadTree(next.id);
    try {
      const runs = await get<Run[]>(`/api/runs?project_id=${next.id}`);
      setRecentRuns(runs.slice(0, 8));
      if (runs.length > 0) {
        runIdRef.current = runs[0].id;
        setRun(await get<Run>(`/api/runs/${runs[0].id}`));
      }
      setPending(await get<Approval[]>("/api/approvals?status=pending"));
    } catch {
      /* ignore */
    }
  }

  async function openFolder(path: string) {
    const created = await post<Project>("/api/projects/open", { path });
    await loadProjects();
    await selectProject(created);
  }

  async function newProject(name: string, parentDir: string) {
    const created = await post<Project>("/api/projects/new", { name, parent_dir: parentDir });
    await loadProjects();
    await loadWorkspaces();
    await selectProject(created);
    flash(`Created project folder: ${created.path}`);
  }

  async function newWorkspace(name: string) {
    const created = await post<Workspace>("/api/workspaces", { name });
    await loadWorkspaces();
    flash(`Created workspace: ${created.path}`);
  }

  async function createWorkspace(text: string): Promise<Project> {
    const words = text.trim().toLowerCase().replace(/[^a-z0-9]+/g, " ").trim().split(/\s+/).slice(0, 5).join("-");
    const created = await post<Project>("/api/projects/new", { name: words || "workspace" });
    await loadProjects();
    await loadWorkspaces();
    setProject(created);
    window.localStorage.setItem("devcrew.project", created.id);
    setFile(null);
    setLogs([]);
    setRun(null);
    setTree([]);
    await loadTree(created.id);
    flash(`Created workspace folder: ${created.path}`);
    return created;
  }

  async function cloneProject(url: string, parentDir: string) {
    const created = await post<Project>("/api/projects/clone", { url, parent_dir: parentDir });
    await loadProjects();
    await loadWorkspaces();
    await selectProject(created);
  }

  async function openFile(path: string) {
    if (!project) return;
    try {
      const data = await get<{ path: string; content: string }>(`/api/files?project_id=${project.id}&path=${encodeURIComponent(path)}`);
      setFile(data);
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err));
    }
  }

  async function saveFile(path: string, content: string) {
    if (!project) return;
    await put("/api/files", { project_id: project.id, path, content });
    setFile({ path, content });
    await loadTree();
    flash(`Saved ${path}`);
  }

  async function startRun(request: string, mode: string, target?: Project) {
    const activeProject = target ?? project;
    if (!activeProject) return;
    setLogs([]);
    const created = await post<Run>("/api/runs", { project_id: activeProject.id, request, mode });
    runIdRef.current = created.id;
    setRun(created);
    addLog("info", `Run started (${mode}): ${request.slice(0, 120)}`);
  }

  async function runControl(action: "pause" | "resume" | "stop" | "undo") {
    const id = runIdRef.current;
    if (!id) return;
    try {
      await post(`/api/runs/${id}/${action}`);
      setTimeout(() => {
        refreshRun();
        refreshApprovals();
      }, 250);
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err));
    }
  }

  async function decideApproval(id: string, decision: "approve" | "reject") {
    try {
      await post(`/api/approvals/${id}/decide`, { decision });
      addLog(decision === "approve" ? "info" : "warn", `You ${decision === "approve" ? "approved" : "rejected"} the request.`);
      refreshApprovals();
      refreshRun();
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err));
    }
  }

  async function steerRun(agentId: string, message: string) {
    const id = runIdRef.current;
    if (!id) return;
    try {
      await post(`/api/runs/${id}/steer`, { agent_id: agentId, message });
      flash("Correction sent to the agent.");
      setBoardTick((tick) => tick + 1);
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err));
    }
  }

  async function stopAll() {
    try {
      const result = await post<{ stopped: number }>("/api/runs/stop-all");
      flash(`Stopped ${result.stopped} active run(s) and reset their projects.`);
      window.setTimeout(() => { refreshRun(); refreshApprovals(); }, 400);
    } catch (err) {
      flash(err instanceof Error ? err.message : String(err));
    }
  }

  function handleWorkflowRun(created: Run) {
    setLogs([]);
    runIdRef.current = created.id;
    setRun(created);
    setTab("workspace");
    addLog("info", `Workflow run started (${created.workflow?.name || created.workflow_id || "workflow"}): ${created.request.slice(0, 100)}`);
  }

  async function reloadSettings() {
    try {
      setSettings(await get<Settings>("/api/settings"));
      await loadProviders();
      await loadAgents();
    } catch {
      /* ignore */
    }
  }

  async function changeTheme(next: string) {
    setSettings((prev) => (prev ? { ...prev, theme: next } : prev));
    try {
      await put("/api/settings", { theme: next });
    } catch {
      flash("Could not save theme");
    }
  }

  async function openRunFromHistory(runId: string) {
    runIdRef.current = runId;
    setRun(await get<Run>(`/api/runs/${runId}`));
    setTab("workspace");
    setTimeout(scheduleRefresh, 200);
  }

  const commands = useMemo<CommandItem[]>(() => {
    const items: CommandItem[] = TABS.map((item, index) => ({
      id: `tab-${item.id}`,
      label: t(lang, `tab.${item.id}`, item.label),
      group: "Go to",
      icon: item.icon,
      hint: index < 9 ? `Alt+${index + 1}` : undefined,
      run: () => setTab(item.id),
    }));
    for (const p of projects) {
      items.push({
        id: `project-${p.id}`,
        label: p.name,
        group: "Projects",
        icon: "folder",
        hint: p.path,
        run: () => selectProject(p),
      });
    }
    items.push({
      id: "toggle-theme",
      label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme",
      group: "Actions",
      icon: theme === "dark" ? "sun" : "moon",
      hint: "Ctrl+Shift+L",
      run: () => changeTheme(theme === "dark" ? "light" : "dark"),
    });
    if (authStatus?.auth_required) {
      items.push({ id: "sign-out", label: t(lang, "action.signOut"), group: "Actions", icon: "logout", run: logout });
    }
    return items;
  }, [projects, theme, lang, authStatus?.auth_required, project]);

  if (authStatus?.login_required) {
    return (
      <div className="h-full flex flex-col min-h-0">
        <AuthScreen status={authStatus} onAuthed={loadAll} />
      </div>
    );
  }

  if (fatal) {
    return (
      <div className="h-full flex items-center justify-center p-6 text-center">
        <div>
          <div className="font-semibold text-bad">Cannot reach the DevCrew backend</div>
          <div className="text-xs text-muted mt-1">{fatal}. Start the app with scripts/start.sh and reload this page.</div>
        </div>
      </div>
    );
  }

  const pendingForRun = pending.filter((a) => !run || a.run_id === run.id);
  const activeChatStream = streams.chat || "";
  const user = authStatus?.user;
  const currentTab = TABS.find((item) => item.id === tab);
  const compact = desktop && collapsed;
  const sidebarWidth = compact ? "md:w-[62px]" : "md:w-60";
  const visibleProjects = projectQuery.trim()
    ? projects.filter((p) => (p.name + " " + p.path).toLowerCase().includes(projectQuery.trim().toLowerCase()))
    : projects;

  return (
    <div className="h-full flex min-h-0">
      {navOpen && (
        <div className="fixed inset-0 z-30 bg-black/50 md:hidden" onClick={() => setNavOpen(false)} aria-hidden="true" />
      )}
      <aside
        className={`fb-sidebar shrink-0 flex flex-col min-h-0 ${navOpen ? "flex fixed inset-y-0 left-0 z-40 w-60" : "hidden"} md:flex md:static ${sidebarWidth}`}
      >
        <div className={`h-12 flex items-center gap-2 border-b border-default px-3 ${compact ? "md:justify-center" : ""}`}>
          <span className="fb-brand-mark">
            <IconByName name="sparkles" size={15} />
          </span>
          {!compact && <span className="fb-brand">DevCrew</span>}
        </div>

        {!compact && (
          <div className="px-2 pt-2">
            <button
              className="fb-nav-item border border-default"
              onClick={() => {
                setNavOpen(false);
                setPaletteOpen(true);
              }}
              title="Command palette"
            >
              <IconByName name="search" size={14} />
              <span>Search…</span>
              <span className="fb-nav-kbd" style={{ opacity: 1 }}>
                <span className="fb-kbd">Ctrl K</span>
              </span>
            </button>
          </div>
        )}

        <div className="flex-1 min-h-0 scroll py-2 px-2 space-y-0.5">
          {!compact && <div className="fb-section-label py-1">Navigation</div>}
          {TABS.filter((item) => item.id !== "admin" || user?.role === "admin").map((item, index) => (
            <button
              key={item.id}
              onClick={() => {
                setTab(item.id);
                setNavOpen(false);
              }}
              className={`fb-nav-item ${tab === item.id ? "active" : ""} ${compact ? "md:justify-center md:px-0" : ""}`}
              aria-current={tab === item.id ? "page" : undefined}
              title={t(lang, `tab.${item.id}`, item.label)}
            >
              <IconByName name={item.icon} size={15} />
              {!compact && <span className="truncate">{t(lang, `tab.${item.id}`, item.label)}</span>}
              {!compact && index < 9 && <span className="fb-nav-kbd">Alt+{index + 1}</span>}
            </button>
          ))}

          {!compact && projects.length > 0 && (
            <>
              <div className="fb-section-label pt-3 pb-1">Projects</div>
              {projects.length > 4 && (
                <input
                  className="input text-xs mb-1"
                  placeholder="Filter projects"
                  value={projectQuery}
                  onChange={(event) => setProjectQuery(event.target.value)}
                  aria-label="Filter projects"
                />
              )}
              {visibleProjects.length === 0 && <div className="text-[11px] text-muted px-2 py-1">No project matches.</div>}
              {visibleProjects.map((p) => (
                <button
                  key={p.id}
                  onClick={() => selectProject(p)}
                  className={`fb-nav-item ${project?.id === p.id ? "active" : ""}`}
                  title={p.path}
                >
                  <IconByName name="folder" size={14} />
                  <span className="truncate">{p.name}</span>
                </button>
              ))}
            </>
          )}

          {!compact && project && recentRuns.length > 0 && (
            <>
              <div className="fb-section-label pt-3 pb-1">Recent runs</div>
              {recentRuns.map((item) => (
                <button
                  key={item.id}
                  onClick={() => {
                    openRunFromHistory(item.id);
                    setNavOpen(false);
                  }}
                  className="fb-nav-item"
                  title={item.request}
                >
                  <IconByName name="history" size={14} />
                  <span className="truncate flex-1">{item.request || item.id}</span>
                  <span className={`text-[10px] ${STATUS_STYLE[item.status] || "text-muted"}`}>{item.status.replace("_", " ")}</span>
                </button>
              ))}
            </>
          )}
        </div>

        <div className="border-t border-default p-2 hidden md:flex flex-col gap-1">
          {authStatus?.auth_required && user && (
            <button className={`fb-nav-item ${compact ? "justify-center px-0" : ""}`} onClick={logout} title={`Log out ${user.username}`}>
              <IconByName name="logout" size={15} />
              {!compact && <span>Log out</span>}
            </button>
          )}
          <button
            className={`fb-nav-item ${compact ? "justify-center px-0" : ""}`}
            onClick={toggleNav}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            <IconByName name="sidebar" size={15} />
            {!compact && <span>Collapse</span>}
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0 min-h-0">
        <header className="fb-topbar h-12 flex items-center gap-2 px-3 shrink-0">
          <button
            className="btn btn-sm btn-icon md:hidden"
            onClick={() => setNavOpen((open) => !open)}
            aria-label="Open navigation"
          >
            <IconByName name="sidebar" size={15} />
          </button>
          <div className="flex items-center gap-2 min-w-0">
            <IconByName name={currentTab?.icon || "sparkles"} size={15} />
            <span className="font-semibold text-sm truncate">{t(lang, `tab.${tab}`, currentTab?.label || tab)}</span>
            {project && (
              <span className="hidden sm:inline text-xs text-muted truncate" title={project.path}>
                / {project.name}
              </span>
            )}
          </div>

          <div className="ml-auto flex items-center gap-1.5">
            <button
              className="fb-pill"
              onClick={() => setTab("overview")}
              title={systemInfo ? `DevCrew v${systemInfo.version}: online. Open the Overview page.` : "Backend offline. Open the Overview page."}
            >
              <span className={`inline-block w-1.5 h-1.5 rounded-full ${systemInfo ? "bg-[var(--ok)]" : "bg-[var(--bad)]"}`} />
              <span className="hidden sm:inline">{systemInfo ? `v${systemInfo.version}` : "offline"}</span>
            </button>
            {settings?.demo_mode && <span className="fb-pill text-warn"><IconByName name="sparkles" size={11} />demo</span>}
            {run && (
              <span className={`fb-pill ${STATUS_STYLE[run.status] || ""}`}>
                <IconByName name="refresh" size={11} />
                {run.status.replace("_", " ")} · {run.stage}
              </span>
            )}
            {run && ["running", "needs_approval", "paused", "stopping"].includes(run.status) && (
              <button className="btn btn-sm btn-bad" onClick={stopAll} title="Emergency stop: stop every active run and reset its project">
                <IconByName name="stop" size={12} />
                <span className="hidden sm:inline">{t(lang, "action.stopAll")}</span>
              </button>
            )}
            <div className="relative">
              <button
                className="btn btn-sm btn-icon"
                onClick={() => setNotifOpen((open) => !open)}
                aria-label={t(lang, "action.notifications")}
                aria-expanded={notifOpen}
                title={t(lang, "action.notifications")}
              >
                <IconByName name="bell" size={15} />
                {notifications.length > 0 && (
                  <span className="absolute -top-1 -right-1 min-w-[15px] h-[15px] rounded-full bg-[var(--accent)] text-white text-[9px] flex items-center justify-center px-1">
                    {notifications.length}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 top-full mt-1 w-80 max-h-80 overflow-auto panel border border-default rounded-lg shadow-lg z-20 p-2 text-xs">
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold">{t(lang, "action.notifications")}</span>
                    <button className="btn btn-sm" onClick={markAllRead}>{t(lang, "action.markAllRead")}</button>
                  </div>
                  {notifications.length === 0 && <div className="text-muted py-2">{t(lang, "action.noNotifications")}</div>}
                  {notifications.map((row) => (
                    <div key={row.id} className="border-t border-default py-1.5">
                      <div className={row.level === "error" ? "text-bad" : row.level === "warn" ? "text-warn" : row.level === "ok" ? "text-ok" : ""}>{row.message}</div>
                      <div className="text-[11px] text-muted">{row.created_at}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <button
              className="btn btn-sm btn-icon"
              onClick={() => changeTheme(theme === "dark" ? "light" : "dark")}
              aria-label="Toggle color theme"
              title={theme === "dark" ? t(lang, "action.light") : t(lang, "action.dark")}
            >
              <IconByName name={theme === "dark" ? "sun" : "moon"} size={15} />
            </button>
            {authStatus?.auth_required && user && (
              <span className="hidden lg:inline-flex items-center gap-1.5 fb-pill" title={`Role: ${user.role}`}>
                <IconByName name="user" size={11} />
                {user.username}
              </span>
            )}
            {user?.role === "admin" && (
              <button
                className={`btn btn-sm ${tab === "admin" ? "btn-primary" : ""}`}
                onClick={() => setTab("admin")}
                title="Open the SaaS dashboard: teams, users, plans, usage and audit"
              >
                <IconByName name="dashboard" size={13} />
                <span className="hidden sm:inline">SaaS</span>
              </button>
            )}
            {authStatus?.auth_required && (
              <button className="btn btn-sm btn-icon" onClick={logout} title={t(lang, "action.signOut")} aria-label={t(lang, "action.signOut")}>
                <IconByName name="logout" size={15} />
              </button>
            )}
          </div>
        </header>

        {toast && (
          <div role="status" className="px-4 py-1.5 text-xs panel-2 border-b border-default text-warn shrink-0">{toast}</div>
        )}

        <main className="flex-1 min-h-0 flex flex-col">
          {tab === "overview" && (
            <Overview
              user={user}
              project={project}
              projects={projects}
              workspaces={workspaces}
              agents={agents}
              settings={settings}
              system={systemInfo}
              onNavigate={setTab}
              onSelectProject={selectProject}
              onProjectsChanged={loadProjects}
            />
          )}
          {tab === "workspace" && (
            <>
              {!project ? (
                <Onboarding
                  onOpenFolder={openFolder}
                  onNewProject={newProject}
                  onClone={cloneProject}
                  hasProvider={providers.some((p) => p.has_key)}
                  onGoSettings={() => setTab("settings")}
                  demoMode={Boolean(settings?.demo_mode)}
                  workspaces={workspaces}
                  projects={projects}
                  project={project}
                  onSelect={selectProject}
                  onNewWorkspace={newWorkspace}
                />
              ) : (
                <div className="flex-1 flex min-h-0">
                  <div className="hidden md:flex min-h-0">
                    <Sidebar
                      projects={projects}
                      project={project}
                      tree={tree}
                      onSelect={selectProject}
                      onOpenFolder={openFolder}
                      onNewProject={newProject}
                      onClone={cloneProject}
                      workspaces={workspaces}
                      onNewWorkspace={newWorkspace}
                      onFile={openFile}
                      activeFile={file?.path || null}
                    />
                  </div>
                  <div className="flex-1 flex flex-col min-w-0 min-h-0">
                    {pendingForRun.length > 0 && <Approvals approvals={pendingForRun} onDecide={decideApproval} />}
                    {run?.error && <div className="px-4 py-2 text-xs text-bad border-b border-default">Run failed: {run.error}</div>}
                    <div className="flex-1 flex min-h-0">
                      <div className="flex-1 flex flex-col min-w-0 min-h-0">
                        <div className="h-[44%] min-h-[190px] border-b border-default flex flex-col min-h-0">
                          <ChatPanel project={project} run={run} chatStream={activeChatStream} onStartRun={startRun} onCreateWorkspace={createWorkspace} onRunControl={runControl} />
                        </div>
                        <div className="flex-1 min-h-0">
                          <CodePanel file={file} run={run} theme={theme} onSave={saveFile} onClose={() => setFile(null)} />
                        </div>
                      </div>
                      <div className="w-[290px] shrink-0 border-l border-default hidden lg:block scroll min-h-0 space-y-2 p-2">
                        <WorkingProcess run={run} agents={agents} />
                        <AgentCards agents={agents} run={run} onSteer={steerRun} />
                      </div>
                    </div>
                    <LogPanel logs={logs} run={run} />
                  </div>
                </div>
              )}
            </>
          )}
          {tab === "live" && <LiveView project={project} />}
          {tab === "admin" && (user?.role === "admin" ? <SaaSAdmin /> : <div className="p-6 text-xs text-muted">Only an admin can open the SaaS dashboard.</div>)}
          {tab === "chat" && (
            <>
              <div className="flex-1 flex min-h-0">
                <div className="flex-1 flex flex-col min-w-0 min-h-0">
                  {pendingForRun.length > 0 && <Approvals approvals={pendingForRun} onDecide={decideApproval} />}
                  {run?.error && <div className="px-4 py-2 text-xs text-bad border-b border-default">Run failed: {run.error}</div>}
                  <div className="flex-1 flex flex-col min-h-0">
                    <ChatPanel variant="full" project={project} run={run} chatStream={activeChatStream} onStartRun={startRun} onCreateWorkspace={createWorkspace} onRunControl={runControl} />
                  </div>
                </div>
                <div className="w-[290px] shrink-0 border-l border-default hidden lg:block scroll min-h-0 space-y-2 p-2">
                  <WorkingProcess run={run} agents={agents} />
                  <AgentCards agents={agents} run={run} onSteer={steerRun} />
                </div>
              </div>
            </>
          )}
          {tab === "board" && <TaskBoard run={run} agents={agents} project={project} boardTick={boardTick} />}
          {tab === "team" && <Team agents={agents} project={project} reloadAgents={loadAgents} onRunStarted={handleWorkflowRun} />}
          {tab === "runs" && <Runs project={project} onOpenRun={openRunFromHistory} />}
          {tab === "compare" && <Compare />}
          {tab === "usage" && <Usage />}
          {tab === "tools" && <Tools project={project} />}
          {tab === "automation" && <Automation projects={projects} project={project} />}
          {tab === "settings" && <SettingsPanel project={project} theme={theme} onTheme={changeTheme} onChanged={reloadSettings} />}
          {tab === "preview" && <PreviewPane />}
          {tab === "artifacts" && <Artifacts project={project} run={run} />}
          {tab === "help" && <HelpPanel />}
        </main>
      </div>

      <CommandPalette open={paletteOpen} items={commands} onClose={() => setPaletteOpen(false)} />
    </div>
  );
}
