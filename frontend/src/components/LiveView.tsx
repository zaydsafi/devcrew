import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { del, get, post, put } from "../api";
import type { Project } from "../types";
import { Card, Empty, Field, Notice, Spinner } from "./ui";
import { IconByName } from "./Icons";

type LiveFile = { path: string; type: string; size?: number; mtime?: number };
type LiveData = {
  files: LiveFile[]; latest: number; server: ServerState;
  static_index?: boolean; dev_command?: string; live_port?: number;
};
type ServerState = { running: boolean; port: number; command: string; url: string; log: string; started_at: string };

const EMPTY_SERVER: ServerState = { running: false, port: 0, command: "", url: "", log: "", started_at: "" };

function clock(value?: number): string {
  if (!value) return "";
  return new Date(value * 1000).toLocaleTimeString([], { hour12: false });
}

function sizeText(value?: number): string {
  if (!value) return "";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

export default function LiveView({ project }: { project: Project | null }) {
  const [data, setData] = useState<LiveData | null>(null);
  const [selected, setSelected] = useState("");
  const [content, setContent] = useState("");
  const [stamp, setStamp] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [paused, setPaused] = useState(false);
  const [frameKey, setFrameKey] = useState(0);
  const changed = useRef<Record<string, number>>({});
  const [recent, setRecent] = useState<string[]>([]);
  const [filter, setFilter] = useState("");
  const [devCommand, setDevCommand] = useState("");
  const [livePort, setLivePort] = useState("");
  const [browse, setBrowse] = useState(false);

  const load = useCallback(async () => {
    if (!project || paused) return;
    try {
      const next = await get<LiveData>(`/api/live/${project.id}/files`);
      setData(next);
      setDevCommand((prev) => (prev === "" ? next.dev_command || "" : prev));
      setLivePort((prev) => (prev === "" ? (next.live_port ? String(next.live_port) : "") : prev));
      setError("");
      for (const item of next.files) {
        if (item.type !== "file" || !item.mtime) continue;
        const before = changed.current[item.path];
        if (before !== undefined && item.mtime > before) {
          setRecent((rows) => [item.path, ...rows.filter((row) => row !== item.path)].slice(0, 6));
        }
        changed.current[item.path] = item.mtime;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [project, paused]);

  const loadFile = useCallback(async (path: string) => {
    if (!project || !path) return;
    try {
      const result = await get<{ path: string; content: string }>(`/api/live/${project.id}/file?path=${encodeURIComponent(path)}`);
      setContent(result.content);
      setStamp(new Date().toLocaleTimeString([], { hour12: false }));
    } catch (err) {
      setContent(`Cannot show this file: ${err instanceof Error ? err.message : String(err)}`);
    }
  }, [project]);

  useEffect(() => {
    setData(null);
    setSelected("");
    setContent("");
    setRecent([]);
    changed.current = {};
    load();
  }, [project?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!project) return;
    const timer = window.setInterval(load, paused ? 60000 : 2500);
    return () => window.clearInterval(timer);
  }, [load, paused, project]);

  useEffect(() => {
    if (!selected || paused) return;
    const timer = window.setInterval(() => loadFile(selected), 4000);
    return () => window.clearInterval(timer);
  }, [selected, paused, loadFile]);

  const server = data?.server || EMPTY_SERVER;

  async function saveLiveSettings() {
    if (!project) return;
    setBusy(true);
    try {
      await put(`/api/live/${project.id}/settings`, { dev_command: devCommand.trim(), live_port: Number(livePort) || 0 });
      setNotice("The live server command and port are saved for this project.");
      setError("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function startServer() {
    if (!project) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const state = await post<ServerState>(`/api/live/${project.id}/server`, {
        command: devCommand.trim(), port: Number(livePort) || 0,
      });
      setData((prev) => (prev ? { ...prev, server: state } : prev));
      setNotice(`The live server is on port ${state.port}.`);
      setFrameKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function stopServer() {
    if (!project) return;
    setBusy(true);
    try {
      await del(`/api/live/${project.id}/server`);
      setData((prev) => (prev ? { ...prev, server: EMPTY_SERVER } : prev));
      setNotice("The live server is stopped.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function restartServer() {
    if (!project) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const state = await post<ServerState>(`/api/live/${project.id}/server/restart`);
      setData((prev) => (prev ? { ...prev, server: state } : prev));
      setNotice(`The live server started again on port ${state.port}.`);
      setFrameKey((value) => value + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const files = useMemo(
    () => (data?.files || []).filter((item) => item.type === "file" && item.path.toLowerCase().includes(filter.trim().toLowerCase())),
    [data, filter],
  );

  if (!project) {
    return <Empty title="No project open">Open a project to watch its files change and to start its live server.</Empty>;
  }

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-7xl mx-auto space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Live project</h2>
          <span className="badge">{project.name}</span>
          {data && <span className="text-xs text-muted">Last change {clock(data.latest) || "—"}</span>}
          <div className="ml-auto flex flex-wrap items-center gap-1">
            <button className={`btn btn-sm ${browse ? "btn-primary" : ""}`} onClick={() => setBrowse((value) => !value)} title="Show the project page without a development server">
              {browse ? "Files and server" : "Browse preview"}
            </button>
            <button className="btn btn-sm" onClick={() => { load(); if (selected) loadFile(selected); }}>Refresh</button>
            <button className="btn btn-sm" onClick={() => setPaused((value) => !value)} title="Stop the auto refresh so the page does not move">
              {paused ? "Resume auto refresh" : "Pause auto refresh"}
            </button>
          </div>
        </div>

        {error && <Notice tone="bad">{error}</Notice>}
        {notice && <Notice tone="ok">{notice}</Notice>}

        {recent.length > 0 && (
          <Notice tone="info">
            Changed while you watch: {recent.join(", ")}
          </Notice>
        )}

        {browse && project && (
          <Card
            title="Project preview"
            right={
              <div className="flex gap-1">
                <button className="btn btn-sm" onClick={() => setFrameKey((value) => value + 1)}>Reload</button>
                <a className="btn btn-sm" href={`/api/live/${project.id}/static/`} target="_blank" rel="noreferrer">New tab</a>
              </div>
            }
          >
            <p className="text-xs text-muted mb-2">This frame shows the project page directly from its folder (index.html). A development server is not needed.</p>
            {!data?.static_index && (
              <Notice tone="info">No index.html at the top of this project. The frame tries public/index.html, dist/index.html and build/index.html.</Notice>
            )}
            <iframe
              key={`static-${frameKey}`}
              title="Project preview"
              src={`/api/live/${project.id}/static/?devcrew=${frameKey}`}
              className="w-full h-[520px] rounded-lg border border-default bg-white"
            />
          </Card>
        )}

        <Card
          title="Live server"
          right={
            <div className="flex items-center gap-1">
              <span className={`badge ${server.running ? "text-ok" : ""}`}>{server.running ? `on port ${server.port}` : "stopped"}</span>
              {server.running ? (
                <button className="btn btn-sm btn-bad" disabled={busy} onClick={stopServer}>Stop</button>
              ) : (
                <button className="btn btn-sm btn-primary" disabled={busy} onClick={startServer}>Start server</button>
              )}
              {server.running && <button className="btn btn-sm" disabled={busy} onClick={restartServer} title="Stop the server and start it again">Restart</button>}
              {server.running && <button className="btn btn-sm" onClick={() => setFrameKey((value) => value + 1)}>Reload page</button>}
              {server.running && (
                <a className="btn btn-sm" href={`${server.url}?devcrew=tab`} target="_blank" rel="noreferrer" title="Open the live page in its own tab">New tab</a>
              )}
            </div>
          }
        >
          <div className="grid gap-2 md:grid-cols-[1fr_120px_auto] items-end mb-2">
            <Field label="Command for this project" hint="Use {port} for the port number. Empty: the owner setting, then auto-detect.">
              <input className="input mono text-xs" placeholder="npm run dev" value={devCommand} onChange={(event) => setDevCommand(event.target.value)} />
            </Field>
            <Field label="Port" hint="Empty: a free port.">
              <input className="input text-xs" type="number" min={1024} max={65000} placeholder="auto" value={livePort} onChange={(event) => setLivePort(event.target.value)} />
            </Field>
            <button className="btn btn-sm mb-3" disabled={busy} onClick={saveLiveSettings}>Save</button>
          </div>
          {!server.running && (
            <div className="text-xs text-muted space-y-1">
              <p>The server runs in the project folder. DevCrew uses the command for this project, then the Settings command, or finds one:</p>
              <p className="mono">npm run dev · python manage.py runserver · python -m http.server</p>
            </div>
          )}
          {server.running && (
            <div className="space-y-2">
              <div className="text-xs text-muted mono break-all">{server.command || "Command hidden"}</div>
              <iframe
                key={frameKey}
                title="Live server"
                src={`${server.url}?devcrew=${frameKey}`}
                className="w-full h-[520px] rounded-lg border border-default bg-white"
              />
              {server.log && (
                <details>
                  <summary className="text-xs font-semibold cursor-pointer">Server output</summary>
                  <pre className="text-[11px] mono whitespace-pre-wrap panel-2 rounded p-2 mt-1 max-h-48 overflow-auto">{server.log}</pre>
                </details>
              )}
            </div>
          )}
        </Card>

        <div className="grid gap-3 lg:grid-cols-[320px_1fr]">
          <Card title={`Files${data ? ` (${files.length})` : ""}`}>
            <input className="input text-xs mb-2" placeholder="Filter files" value={filter} onChange={(event) => setFilter(event.target.value)} />
            {!data && <Spinner label="Reading the project…" />}
            <div className="max-h-[520px] overflow-auto space-y-0.5">
              {files.map((item) => (
                <button
                  key={item.path}
                  onClick={() => { setSelected(item.path); loadFile(item.path); }}
                  className={`w-full text-left px-2 py-1 rounded text-xs mono truncate ${selected === item.path ? "bg-[var(--panel-2)] font-semibold" : "hover:bg-[var(--panel-2)]"}`}
                  title={`${item.path} — changed ${clock(item.mtime)}`}
                >
                  <span className="inline-flex items-center gap-1.5 w-full">
                    <IconByName name="file" size={11} />
                    <span className="truncate flex-1">{item.path}</span>
                    <span className="text-[10px] text-muted shrink-0">{sizeText(item.size)}</span>
                  </span>
                </button>
              ))}
              {data && files.length === 0 && <div className="text-xs text-muted p-2">No file matches.</div>}
            </div>
          </Card>

          <Card
            title={selected || "File"}
            right={selected ? <span className="text-[11px] text-muted">updated {stamp}</span> : undefined}
          >
            {!selected && <div className="text-xs text-muted">Pick a file on the left. It reloads every few seconds, so you see the code as the agents write it.</div>}
            {selected && (
              <pre className="text-[12px] mono whitespace-pre-wrap panel-2 rounded p-3 max-h-[540px] overflow-auto">{content || "Loading…"}</pre>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
