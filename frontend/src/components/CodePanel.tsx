import { useEffect, useState } from "react";
import Editor from "@monaco-editor/react";
import { get } from "../api";
import type { Run } from "../types";

type OpenFile = { path: string; content: string };

type Props = {
  file: OpenFile | null;
  run: Run | null;
  theme: string;
  onSave: (path: string, content: string) => Promise<void>;
  onClose: () => void;
};

const LANG: Record<string, string> = {
  ts: "typescript", tsx: "typescript", js: "javascript", jsx: "javascript", py: "python", json: "json",
  md: "markdown", css: "css", html: "html", yml: "yaml", yaml: "yaml", sql: "sql", sh: "shell", rs: "rust", go: "go", java: "java",
};

function languageFor(path: string): string {
  const ext = path.split(".").pop() || "";
  return LANG[ext] || "plaintext";
}

export default function CodePanel({ file, run, theme, onSave, onClose }: Props) {
  const [tab, setTab] = useState<"file" | "changes" | "reports">("file");
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [artifact, setArtifact] = useState<{ name: string; content: string } | null>(null);
  const [artifactError, setArtifactError] = useState("");

  useEffect(() => {
    setDraft(null);
    if (file) setTab("file");
  }, [file?.path]);

  useEffect(() => {
    if (tab === "file" && file) setTab("file");
  }, [file?.path]);

  const reports = run?.artifacts ? Object.keys(run.artifacts) : [];
  const changes = run?.changes || [];

  async function openArtifact(name: string) {
    if (!run) return;
    setArtifactError("");
    try {
      const data = await get<{ name: string; content: string }>(`/api/runs/${run.id}/artifact?name=${encodeURIComponent(name)}`);
      setArtifact(data);
    } catch (err) {
      setArtifactError(err instanceof Error ? err.message : String(err));
    }
  }

  async function save() {
    if (!file || draft === null) return;
    setSaving(true);
    try {
      await onSave(file.path, draft);
      setDraft(null);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex flex-col h-full min-h-0">
      <div className="flex items-center gap-1 px-2 py-1.5 border-b border-default">
        <button className={`btn btn-sm ${tab === "file" ? "btn-primary" : ""}`} onClick={() => setTab("file")}>Editor</button>
        <button className={`btn btn-sm ${tab === "changes" ? "btn-primary" : ""}`} onClick={() => setTab("changes")}>Changes ({changes.length})</button>
        <button className={`btn btn-sm ${tab === "reports" ? "btn-primary" : ""}`} onClick={() => setTab("reports")}>Reports ({reports.length})</button>
        <div className="ml-auto text-xs text-muted mono truncate max-w-[40%]">{file?.path || ""}</div>
        {tab === "file" && file && (
          <>
            {draft !== null && <button className="btn btn-sm btn-primary" disabled={saving} onClick={save}>{saving ? "Saving…" : "Save"}</button>}
            <button className="btn btn-sm" onClick={onClose}>Close</button>
          </>
        )}
      </div>

      {tab === "file" && (
        <div className="flex-1 min-h-0">
          {!file ? (
            <div className="h-full flex items-center justify-center text-xs text-muted p-4 text-center">
              Pick a file in the left panel to view or edit it. Agent changes appear in the Changes tab.
            </div>
          ) : (
            <Editor
              height="100%"
              language={languageFor(file.path)}
              theme={theme === "dark" ? "vs-dark" : "light"}
              value={draft ?? file.content}
              onChange={(value) => setDraft(value ?? "")}
              options={{ minimap: { enabled: false }, fontSize: 13, automaticLayout: true, scrollBeyondLastLine: false }}
            />
          )}
        </div>
      )}

      {tab === "changes" && (
        <div className="flex-1 min-h-0 scroll p-3 space-y-3">
          {changes.length === 0 && <div className="text-xs text-muted">No agent file changes yet. Start a run to see diffs here.</div>}
          {changes.map((change) => (
            <div key={change.id} className="card p-2">
              <div className="text-xs font-semibold mono mb-1">{change.path}</div>
              <pre className="text-[11px] mono whitespace-pre-wrap text-muted max-h-48 overflow-auto">{change.diff || "(no diff recorded)"}</pre>
            </div>
          ))}
        </div>
      )}

      {tab === "reports" && (
        <div className="flex-1 min-h-0 flex">
          <div className="w-40 border-r border-default p-2 space-y-1 overflow-auto">
            {reports.length === 0 && <div className="text-xs text-muted">No reports yet.</div>}
            {reports.map((name) => (
              <button key={name} className="btn btn-sm w-full" onClick={() => openArtifact(name)}>{name}</button>
            ))}
          </div>
          <div className="flex-1 min-w-0 scroll p-3">
            {artifactError && <div className="text-xs text-bad">{artifactError}</div>}
            {!artifact && !artifactError && <div className="text-xs text-muted">Choose a report: requirements, design, review, security or docs.</div>}
            {artifact && (
              <pre className="text-xs whitespace-pre-wrap mono">{artifact.content}</pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
