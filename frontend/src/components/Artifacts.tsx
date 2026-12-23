import { useEffect, useState } from "react";
import { del, get, post } from "../api";
import type { DocumentRow, Project, Run } from "../types";
import { Card, Notice } from "./ui";
import Markdown from "./Markdown";
import { IconByName } from "./Icons";

type Props = { project: Project | null; run: Run | null };

export default function Artifacts({ project, run }: Props) {
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState<DocumentRow | null>(null);
  const [reportName, setReportName] = useState<string | null>(null);
  const [reportContent, setReportContent] = useState("");
  const [reportError, setReportError] = useState("");

  const reports = run?.artifacts ? Object.keys(run.artifacts) : [];

  async function loadDocs() {
    if (!project) {
      setDocs([]);
      return;
    }
    try {
      setDocs(await get<DocumentRow[]>(`/api/documents?project_id=${project.id}`));
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    setSelectedDoc(null);
    setReportName(null);
    setReportContent("");
    setReportError("");
    loadDocs();
  }, [project?.id]);

  async function addDoc() {
    if (!project || !name.trim() || !content.trim()) return;
    setBusy(true);
    setError("");
    try {
      await post("/api/documents", { project_id: project.id, name: name.trim(), content: content.trim() });
      setName("");
      setContent("");
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function removeDoc(id: string) {
    try {
      await del(`/api/documents/${id}`);
      if (selectedDoc?.id === id) setSelectedDoc(null);
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function openReport(key: string) {
    if (!run) return;
    setReportError("");
    setReportContent("");
    try {
      const data = await get<{ name: string; content: string }>(`/api/runs/${run.id}/artifact?name=${encodeURIComponent(key)}`);
      setReportName(key);
      setReportContent(data.content || "");
    } catch (err) {
      setReportName(key);
      setReportError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-6xl mx-auto space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Artifacts</h2>
          <span className="text-xs text-muted">Project documents and the reports from the latest run.</span>
        </div>
        {error && <Notice tone="bad">{error}</Notice>}
        {!project && <Notice>Open a project to see its documents and reports.</Notice>}

        <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
          <div className="space-y-4">
            <Card title={`Run reports (${reports.length})`}>
              {!run && <div className="text-xs text-muted">No run yet. Start a run to get reports.</div>}
              {run && reports.length === 0 && <div className="text-xs text-muted">This run has no reports yet.</div>}
              <div className="space-y-1">
                {reports.map((key) => (
                  <button
                    key={key}
                    onClick={() => openReport(key)}
                    className={`fb-nav-item ${reportName === key && !selectedDoc ? "active" : ""}`}
                  >
                    <IconByName name="file" size={13} />
                    <span className="truncate">{key}</span>
                  </button>
                ))}
              </div>
            </Card>

            <Card title={`Project documents (${docs.length})`}>
              {project && (
                <div className="space-y-2 mb-3">
                  <input className="input" placeholder="Document name" value={name} onChange={(e) => setName(e.target.value)} />
                  <textarea
                    className="input text-xs resize-y"
                    rows={4}
                    placeholder="Paste notes, specs or docs here. Agents read the most relevant parts."
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                  />
                  <button className="btn btn-sm btn-primary" disabled={busy || !name.trim() || !content.trim()} onClick={addDoc}>
                    <IconByName name="plus" size={12} />
                    Add document
                  </button>
                </div>
              )}
              {project && docs.length === 0 && <div className="text-xs text-muted">No documents yet.</div>}
              <div className="space-y-1">
                {docs.map((doc) => (
                  <div key={doc.id} className="flex items-center gap-1">
                    <button
                      onClick={() => { setSelectedDoc(doc); setReportName(null); }}
                      className={`fb-nav-item flex-1 ${selectedDoc?.id === doc.id ? "active" : ""}`}
                    >
                      <IconByName name="archive" size={13} />
                      <span className="truncate">{doc.name}</span>
                      <span className="ml-auto text-[10px] text-muted">{doc.chars ?? 0}</span>
                    </button>
                    <button className="btn btn-sm btn-icon" title="Delete document" onClick={() => removeDoc(doc.id)}>
                      <IconByName name="x" size={12} />
                    </button>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <Card title={selectedDoc ? selectedDoc.name : reportName ? `Report · ${reportName}` : "Viewer"}>
            {!selectedDoc && !reportName && (
              <div className="h-64 flex flex-col items-center justify-center text-center text-xs text-muted gap-2">
                <IconByName name="archive" size={22} />
                Pick a document or a run report to read it here.
              </div>
            )}
            {selectedDoc && (
              <div className="space-y-2">
                <div className="text-[11px] text-muted">Project document · {selectedDoc.chars ?? 0} characters</div>
                <div className="text-sm leading-relaxed">
                  <Markdown content={selectedDoc.content || ""} />
                </div>
              </div>
            )}
            {!selectedDoc && reportName && (
              <div className="space-y-2">
                {reportError && <Notice tone="bad">{reportError}</Notice>}
                {reportContent && (
                  <div className="text-sm leading-relaxed">
                    <Markdown content={reportContent} />
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
