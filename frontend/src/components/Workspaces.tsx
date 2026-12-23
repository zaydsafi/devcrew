import { useState } from "react";
import { IconByName } from "./Icons";
import type { Project, Workspace } from "../types";

type Props = {
  workspaces: Workspace[];
  projects: Project[];
  project: Project | null;
  onSelect: (project: Project) => void;
  onNewWorkspace: (name: string) => Promise<void>;
  onNewProject: (name: string, parentDir: string) => Promise<void>;
};

function parentOf(path: string): string {
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return (cut > 0 ? path.slice(0, cut) : "").toLowerCase();
}

/** Workspace folders and the projects inside them. Used in the sidebar and on the welcome screen. */
export default function Workspaces({ workspaces, projects, project, onSelect, onNewWorkspace, onNewProject }: Props) {
  const [wsName, setWsName] = useState("");
  const [wsMode, setWsMode] = useState(false);
  const [openWs, setOpenWs] = useState<string | null>(null);
  const [projectName, setProjectName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function projectsIn(workspace: Workspace): Project[] {
    return projects.filter((item) => parentOf(item.path) === workspace.path.toLowerCase());
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <span className="text-xs font-semibold">Workspaces</span>
        <button className="btn btn-sm" onClick={() => setWsMode(!wsMode)}>{wsMode ? "Cancel" : "New"}</button>
      </div>
      {wsMode && (
        <div className="space-y-1 mb-2">
          <input
            className="input"
            placeholder="Workspace name"
            value={wsName}
            onChange={(e) => setWsName(e.target.value)}
            aria-label="Workspace name"
          />
          <button
            className="btn btn-sm btn-primary w-full"
            disabled={busy || !wsName.trim()}
            onClick={() => run(async () => { await onNewWorkspace(wsName.trim()); setWsName(""); setWsMode(false); })}
          >
            Create workspace
          </button>
        </div>
      )}
      <div className="space-y-0.5 max-h-44 overflow-auto scroll">
        {workspaces.length === 0 && <div className="text-[11px] text-muted">No workspaces yet. Press New to make one.</div>}
        {workspaces.map((workspace) => (
          <div key={workspace.path}>
            <button
              className="w-full text-left px-2 py-1 rounded text-xs hover:bg-[var(--panel-2)] flex items-center justify-between gap-1"
              onClick={() => { setOpenWs(openWs === workspace.path ? null : workspace.path); setProjectName(""); }}
              title={workspace.path}
            >
              <span className="inline-flex items-center gap-1.5 truncate">
                <IconByName name="folder" size={12} />
                <span className="truncate">{workspace.name}</span>
              </span>
              <span className="text-muted">{workspace.projects}</span>
            </button>
            {openWs === workspace.path && (
              <div className="pl-3 pt-1 space-y-1">
                {projectsIn(workspace).map((item) => (
                  <button
                    key={item.id}
                    className={`w-full text-left px-2 py-1 rounded text-xs truncate ${project?.id === item.id ? "bg-[var(--panel-2)] font-semibold" : "hover:bg-[var(--panel-2)]"}`}
                    onClick={() => onSelect(item)}
                  >
                    {item.name}
                  </button>
                ))}
                {projectsIn(workspace).length === 0 && <div className="text-[11px] text-muted">No project yet.</div>}
                <input
                  className="input text-xs"
                  placeholder="Project name"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  aria-label={`New project in ${workspace.name}`}
                />
                <button
                  className="btn btn-sm w-full"
                  disabled={busy || !projectName.trim()}
                  onClick={() => run(async () => { await onNewProject(projectName.trim(), workspace.path); setProjectName(""); })}
                >
                  Create project here
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
      {error && <div className="text-xs text-bad break-words mt-1">{error}</div>}
    </div>
  );
}
