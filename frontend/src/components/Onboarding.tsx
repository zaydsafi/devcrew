import { useState } from "react";
import { Card } from "./ui";
import Workspaces from "./Workspaces";
import type { Project, Workspace } from "../types";

type Props = {
  onOpenFolder: (path: string) => Promise<void>;
  onNewProject: (name: string, parentDir: string) => Promise<void>;
  onClone: (url: string, parentDir: string) => Promise<void>;
  hasProvider: boolean;
  onGoSettings: () => void;
  demoMode: boolean;
  workspaces: Workspace[];
  projects: Project[];
  project: Project | null;
  onSelect: (project: Project) => void;
  onNewWorkspace: (name: string) => Promise<void>;
};

export default function Onboarding({ onOpenFolder, onNewProject, onClone, hasProvider, onGoSettings, demoMode, workspaces, projects, project, onSelect, onNewWorkspace }: Props) {
  const [path, setPath] = useState("");
  const [name, setName] = useState("");
  const [parent, setParent] = useState("");
  const [url, setUrl] = useState("");
  const [tab, setTab] = useState<"open" | "new" | "clone">("open");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
    <div className="flex-1 scroll p-4 md:p-8">
      <div className="max-w-3xl mx-auto space-y-4">
        <div>
          <h1 className="text-2xl font-bold">Welcome to DevCrew</h1>
          <p className="text-sm text-muted mt-1">
            A team of AI agents that plans, writes, tests, reviews and documents code in your project folder. You approve commands and the final merge.
          </p>
        </div>

        <div className="grid gap-3 md:grid-cols-3">
          <Card title="1. Add a model provider">
            <p className="text-xs text-muted mb-2">OpenRouter is the default. OpenAI, Anthropic, Gemini, Groq, Mistral, DeepSeek and Ollama also work.</p>
            <div className={`text-xs font-semibold ${hasProvider || demoMode ? "text-ok" : "text-warn"}`}>
              {demoMode ? "Demo mode is on (offline fake model)." : hasProvider ? "A provider key is saved." : "No key yet."}
            </div>
            <button className="btn btn-sm mt-2" onClick={onGoSettings}>{hasProvider || demoMode ? "Open settings" : "Add a key"}</button>
          </Card>
          <Card title="2. Open a project folder">
            <p className="text-xs text-muted">Agents can only read and write inside the folder you choose. It can be an empty folder.</p>
          </Card>
          <Card title="3. Give a task">
            <p className="text-xs text-muted">Type a task in the chat and press Start run. Watch the agents on the task board, then approve the merge.</p>
          </Card>
        </div>

        <Card title="Workspaces">
          <p className="text-xs text-muted mb-2">A workspace is a folder. Make one, open it, then make your project inside it.</p>
          <Workspaces
            workspaces={workspaces}
            projects={projects}
            project={project}
            onSelect={onSelect}
            onNewWorkspace={onNewWorkspace}
            onNewProject={onNewProject}
          />
        </Card>

        <Card title="Choose a project">
          <div className="flex gap-1 mb-3">
            <button className={`btn btn-sm ${tab === "open" ? "btn-primary" : ""}`} onClick={() => setTab("open")}>Open a folder</button>
            <button className={`btn btn-sm ${tab === "new" ? "btn-primary" : ""}`} onClick={() => setTab("new")}>New project</button>
            <button className={`btn btn-sm ${tab === "clone" ? "btn-primary" : ""}`} onClick={() => setTab("clone")}>Clone a repository</button>
          </div>
          {tab === "open" && (
            <div className="flex flex-col sm:flex-row gap-2">
              <input className="input mono" placeholder="Full path of the folder, e.g. /home/you/projects/my-app" value={path} onChange={(e) => setPath(e.target.value)} />
              <button className="btn btn-primary" disabled={busy || !path.trim()} onClick={() => run(() => onOpenFolder(path.trim()))}>Open folder</button>
            </div>
          )}
          {tab === "new" && (
            <div className="flex flex-col sm:flex-row gap-2">
              <input className="input" placeholder="Project name" value={name} onChange={(e) => setName(e.target.value)} />
              <input className="input mono" placeholder="Parent folder (optional)" value={parent} onChange={(e) => setParent(e.target.value)} />
              <button className="btn btn-primary" disabled={busy || !name.trim()} onClick={() => run(() => onNewProject(name.trim(), parent.trim()))}>Create</button>
            </div>
          )}
          {tab === "clone" && (
            <div className="flex flex-col sm:flex-row gap-2">
              <input className="input mono" placeholder="Repository URL" value={url} onChange={(e) => setUrl(e.target.value)} />
              <input className="input mono" placeholder="Parent folder path" value={parent} onChange={(e) => setParent(e.target.value)} />
              <button className="btn btn-primary" disabled={busy || !url.trim() || !parent.trim()} onClick={() => run(() => onClone(url.trim(), parent.trim()))}>Clone</button>
            </div>
          )}
          {tab === "new" && <div className="text-xs text-muted mt-2">Leave the parent empty and DevCrew makes the folder in its workspaces folder.</div>}
          {error && <div className="text-xs text-bad mt-2">{error}</div>}
        </Card>
      </div>
    </div>
  );
}
