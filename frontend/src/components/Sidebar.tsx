import { useEffect, useState } from "react";
import { get } from "../api";
import { IconByName } from "./Icons";
import Workspaces from "./Workspaces";
import type { Project, Workspace } from "../types";

export type TreeEntry = { path: string; name: string; type: string };
type SearchHit = { path: string; line: number; score: number; preview: string };

type Props = {
  projects: Project[];
  project: Project | null;
  tree: TreeEntry[];
  onSelect: (project: Project) => void;
  onOpenFolder: (path: string) => Promise<void>;
  onNewProject: (name: string, parentDir: string) => Promise<void>;
  onClone: (url: string, parentDir: string) => Promise<void>;
  onFile: (path: string) => void;
  activeFile: string | null;
  workspaces: Workspace[];
  onNewWorkspace: (name: string) => Promise<void>;
};

export default function Sidebar({ projects, project, tree, onSelect, onOpenFolder, onNewProject, onClone, onFile, activeFile, workspaces, onNewWorkspace }: Props) {
  const [folder, setFolder] = useState("");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [parent, setParent] = useState("");
  const [mode, setMode] = useState<"open" | "new" | "clone" | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchHit[] | null>(null);
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState("");
  useEffect(() => {
    setResults(null);
    setQuery("");
    setSearchError("");
  }, [project?.id]);

  async function search(event?: React.FormEvent) {
    event?.preventDefault();
    if (!project || !query.trim()) return;
    setSearchBusy(true);
    setSearchError("");
    try {
      const data = await get<{ results: SearchHit[] }>(`/api/projects/${project.id}/semantic-search?q=${encodeURIComponent(query.trim())}`);
      setResults(data.results);
    } catch (err) {
      setSearchError(err instanceof Error ? err.message : String(err));
    } finally {
      setSearchBusy(false);
    }
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
      setMode(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="w-64 shrink-0 border-r border-default panel flex flex-col min-h-0">
      <div className="p-3 border-b border-default">
        <div className="text-xs font-semibold mb-1">Project</div>
        <select
          className="input"
          value={project?.id || ""}
          onChange={(event) => {
            const found = projects.find((p) => p.id === event.target.value);
            if (found) onSelect(found);
          }}
          aria-label="Select project"
        >
          <option value="">No project</option>
          {projects.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
        {project && <div className="text-[11px] text-muted mt-1 break-all">{project.path}</div>}
        <div className="flex gap-1 mt-2">
          <button className="btn btn-sm flex-1" onClick={() => setMode(mode === "open" ? null : "open")}>Open</button>
          <button className="btn btn-sm flex-1" onClick={() => setMode(mode === "new" ? null : "new")}>New</button>
          <button className="btn btn-sm flex-1" onClick={() => setMode(mode === "clone" ? null : "clone")}>Clone</button>
        </div>
        {mode && (
          <div className="mt-2 space-y-2">
            {mode === "open" && (
              <>
                <input className="input" placeholder="/path/to/your/project" value={folder} onChange={(e) => setFolder(e.target.value)} />
                <button className="btn btn-sm btn-primary w-full" disabled={busy || !folder.trim()} onClick={() => run(() => onOpenFolder(folder.trim()))}>Open folder</button>
              </>
            )}
            {mode === "new" && (
              <>
                <input className="input" placeholder="Project name" value={name} onChange={(e) => setName(e.target.value)} />
                <input className="input" placeholder="Parent folder (optional)" value={parent} onChange={(e) => setParent(e.target.value)} />
                <div className="text-[11px] text-muted">Leave the parent empty to use the DevCrew workspaces folder.</div>
                <button className="btn btn-sm btn-primary w-full" disabled={busy || !name.trim()} onClick={() => run(() => onNewProject(name.trim(), parent.trim()))}>Create project</button>
              </>
            )}
            {mode === "clone" && (
              <>
                <input className="input" placeholder="https://github.com/user/repo.git" value={url} onChange={(e) => setUrl(e.target.value)} />
                <input className="input" placeholder="Parent folder (optional)" value={parent} onChange={(e) => setParent(e.target.value)} />
                <button className="btn btn-sm btn-primary w-full" disabled={busy || !url.trim()} onClick={() => run(() => onClone(url.trim(), parent.trim()))}>Clone repository</button>
              </>
            )}
            {error && <div className="text-xs text-bad break-words">{error}</div>}
          </div>
        )}
      </div>
      <div className="px-3 py-2 border-b border-default">
        <Workspaces
          workspaces={workspaces}
          projects={projects}
          project={project}
          onSelect={onSelect}
          onNewWorkspace={onNewWorkspace}
          onNewProject={onNewProject}
        />
      </div>
      <div className="px-3 py-2 border-b border-default">
        <form onSubmit={search} className="flex gap-1">
          <input
            className="input text-xs"
            placeholder="Search code by meaning"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            disabled={!project}
            aria-label="Search code by meaning"
          />
          <button className="btn btn-sm" type="submit" disabled={!project || !query.trim() || searchBusy}>{searchBusy ? "…" : "Find"}</button>
        </form>
        {searchError && <div className="text-[11px] text-bad mt-1">{searchError}</div>}
        {results !== null && (
          <button className="btn btn-sm mt-1 w-full" onClick={() => { setResults(null); setQuery(""); }}>Back to files</button>
        )}
      </div>
      <div className="px-3 py-2 text-xs font-semibold border-b border-default flex items-center justify-between">
        <span>{results !== null ? `Matches (${results.length})` : "Files"}</span>
        <span className="text-muted font-normal">{results !== null ? "local embeddings" : tree.length}</span>
      </div>
      <div className="flex-1 min-h-0 scroll p-1">
        {results !== null ? (
          <>
            {results.length === 0 && <div className="text-xs text-muted p-2">No matching code found.</div>}
            {results.map((hit, index) => (
              <button
                key={`${hit.path}-${hit.line}-${index}`}
                onClick={() => onFile(hit.path)}
                className="w-full text-left px-2 py-1 rounded text-xs hover:bg-[var(--panel-2)]"
                title={hit.preview}
              >
                <div className="mono truncate">{hit.path}:{hit.line} <span className="text-muted">{hit.score}</span></div>
                <div className="text-[11px] text-muted truncate">{hit.preview}</div>
              </button>
            ))}
          </>
        ) : (
          <>
            {!project && <div className="text-xs text-muted p-2">Open a project folder to see its files.</div>}
            {project && tree.length === 0 && <div className="text-xs text-muted p-2">This folder is empty.</div>}
            {tree.map((entry) => (
              <button
                key={entry.path}
                disabled={entry.type === "dir"}
                onClick={() => entry.type === "file" && onFile(entry.path)}
                className={`w-full text-left px-2 py-1 rounded text-xs mono truncate ${
                  activeFile === entry.path ? "bg-[var(--panel-2)] font-semibold" : entry.type === "dir" ? "text-muted cursor-default" : "hover:bg-[var(--panel-2)]"
                }`}
                title={entry.path}
              >
                <span className="inline-flex items-center gap-1.5">
                  <IconByName name={entry.type === "dir" ? "folder" : "file"} size={12} />
                  <span className="truncate">{entry.path}</span>
                </span>
              </button>
            ))}
          </>
        )}
      </div>
    </aside>
  );
}
