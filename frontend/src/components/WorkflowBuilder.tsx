import { useEffect, useRef, useState } from "react";
import { del, get, post, put } from "../api";
import type { Agent, Project, Run, Workflow, WorkflowNode } from "../types";
import { Notice } from "./ui";

type Draft = { id: string; name: string; description: string; builtin: number; nodes: WorkflowNode[] };

const NODE_W = 180;
const NODE_H = 74;

type Props = {
  agents: Agent[];
  project: Project | null;
  reloadKey: number;
  selectId: string | null;
  onRunStarted: (run: Run) => void;
};

export default function WorkflowBuilder({ agents, project, reloadKey, selectId, onRunStarted }: Props) {
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "bad" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [request, setRequest] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const canvasRef = useRef<HTMLDivElement>(null);
  const dragRef = useRef<{ id: string; dx: number; dy: number } | null>(null);

  async function load(select?: string | null) {
    setLoading(true);
    setError("");
    try {
      const list = await get<Workflow[]>("/api/workflows");
      setWorkflows(list);
      const wanted = select || selectId;
      if (wanted) {
        const found = list.find((w) => w.id === wanted);
        if (found) {
          setDraft(toDraft(found));
          setSelectedNode(null);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [reloadKey]);
  useEffect(() => { if (selectId) load(selectId); }, [selectId]);

  function toDraft(workflow: Workflow): Draft {
    return {
      id: workflow.id, name: workflow.name, description: workflow.description, builtin: workflow.builtin,
      nodes: (workflow.graph?.nodes || []).map((node) => ({ ...node, depends_on: [...(node.depends_on || [])] })),
    };
  }

  function startNew() {
    setMessage(null);
    setSelectedNode(null);
    setDraft({ id: "", name: "New workflow", description: "", builtin: 0, nodes: [{ id: "n1", title: "Step 1", type: "agent", agent_id: agents[0]?.id || "coder-backend", description: "", depends_on: [], repeat: 1, x: 40, y: 60 }] });
  }

  function addNode(type: "agent" | "approval") {
    if (!draft) return;
    const numbers = draft.nodes.map((n) => parseInt(n.id.replace(/\D/g, ""), 10) || 0);
    const nextId = `n${Math.max(0, ...numbers) + 1}`;
    const last = draft.nodes[draft.nodes.length - 1];
    const node: WorkflowNode = {
      id: nextId, title: type === "approval" ? "Approve" : `Step ${draft.nodes.length + 1}`, type,
      agent_id: type === "approval" ? "manager" : agents.find((a) => a.id.startsWith("coder"))?.id || agents[0]?.id || "coder-backend",
      description: "", depends_on: last ? [last.id] : [], repeat: 1,
      x: 40 + ((draft.nodes.length * 210) % 800), y: 60 + Math.floor((draft.nodes.length * 210) / 800) * 120,
    };
    setDraft({ ...draft, nodes: [...draft.nodes, node] });
    setSelectedNode(node.id);
  }

  function updateNode(id: string, patch: Partial<WorkflowNode>) {
    if (!draft) return;
    setDraft({ ...draft, nodes: draft.nodes.map((n) => (n.id === id ? { ...n, ...patch } : n)) });
  }

  function removeNode(id: string) {
    if (!draft) return;
    setDraft({
      ...draft,
      nodes: draft.nodes.filter((n) => n.id !== id).map((n) => ({ ...n, depends_on: n.depends_on.filter((d) => d !== id) })),
    });
    setSelectedNode(null);
  }

  function onDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    const drag = dragRef.current;
    const node = draft?.nodes.find((n) => n.id === drag?.id);
    if (!drag || !node || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.max(0, Math.round(event.clientX - rect.left - drag.dx));
    const y = Math.max(0, Math.round(event.clientY - rect.top - drag.dy));
    updateNode(node.id, { x, y });
    dragRef.current = null;
  }

  function payload(): { name: string; description: string; graph: { nodes: WorkflowNode[] } } | null {
    if (!draft) return null;
    return { name: draft.name.trim(), description: draft.description.trim(), graph: { nodes: draft.nodes } };
  }

  async function save() {
    if (!draft) return;
    const body = payload();
    if (!body) return;
    setBusy(true);
    setMessage(null);
    try {
      const saved = draft.id
        ? await put<Workflow>(`/api/workflows/${draft.id}`, body)
        : await post<Workflow>("/api/workflows", body);
      setDraft(toDraft(saved));
      await load(saved.id);
      setMessage({ tone: "ok", text: `Saved "${saved.name}".` });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  async function cloneWorkflow() {
    if (!draft) return;
    if (!draft.id) { setMessage({ tone: "info", text: "Save the workflow first." }); return; }
    try {
      const copy = await post<Workflow>(`/api/workflows/${draft.id}/clone`);
      setSelectedNode(null);
      await load(copy.id);
      setMessage({ tone: "ok", text: `Cloned as "${copy.name}". You can now edit it.` });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function remove() {
    if (!draft?.id) return;
    try {
      await del(`/api/workflows/${draft.id}`);
      setDraft(null);
      await load("");
      setMessage({ tone: "ok", text: "Workflow deleted." });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function runWorkflow() {
    if (!draft?.id || !project || !request.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      await save();
      const run = await post<Run>("/api/runs", { project_id: project.id, request: request.trim(), mode: "workflow", workflow_id: draft.id });
      onRunStarted(run);
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  const node = draft?.nodes.find((n) => n.id === selectedNode) || null;
  const readOnly = Boolean(draft?.builtin);
  const agentName = (id: string) => agents.find((a) => a.id === id)?.name || id;

  return (
    <div className="flex gap-3 min-h-0">
      <div className="w-52 shrink-0 space-y-2">
        <div className="flex gap-1">
          <button className="btn btn-sm btn-primary" onClick={startNew}>New workflow</button>
        </div>
        {loading && <div className="text-xs text-muted">Loading…</div>}
        {workflows.map((workflow) => (
          <button
            key={workflow.id}
            onClick={() => { setMessage(null); setSelectedNode(null); setDraft(toDraft(workflow)); }}
            className={`w-full text-left px-2 py-1.5 rounded-lg border text-xs ${draft?.id === workflow.id ? "border-[var(--accent)] panel" : "border-transparent hover:bg-[var(--panel-2)]"}`}
          >
            <div className="font-semibold flex items-center gap-1">
              <span className="truncate">{workflow.name}</span>
              {workflow.builtin ? <span className="badge">template</span> : null}
            </div>
            <div className="text-[11px] text-muted">{workflow.node_count} steps</div>
          </button>
        ))}
      </div>

      <div className="flex-1 min-w-0 space-y-3">
        {error && <Notice tone="bad">{error}</Notice>}
        {message && <Notice tone={message.tone === "bad" ? "bad" : message.tone === "ok" ? "ok" : "info"}>{message.text}</Notice>}
        {!draft && !loading && (
          <div className="card p-6 text-center text-xs text-muted">
            Pick a workflow on the left, open one from Templates, or press New workflow to build your own.
          </div>
        )}
        {draft && (
          <>
            <div className="flex flex-wrap gap-2 items-center">
              <input className="input !w-56" value={draft.name} disabled={readOnly} onChange={(e) => setDraft({ ...draft, name: e.target.value })} aria-label="Workflow name" />
              <input className="input flex-1 min-w-[160px]" value={draft.description} disabled={readOnly} placeholder="Short description" onChange={(e) => setDraft({ ...draft, description: e.target.value })} />
              {!readOnly && <button className="btn btn-sm" onClick={() => addNode("agent")}>+ Agent step</button>}
              {!readOnly && <button className="btn btn-sm" onClick={() => addNode("approval")}>+ Approval step</button>}
              {!readOnly && <button className="btn btn-sm btn-primary" disabled={busy} onClick={save}>Save</button>}
              <button className="btn btn-sm" onClick={cloneWorkflow}>Clone</button>
              {!readOnly && draft.id && <button className="btn btn-sm btn-bad" onClick={remove}>Delete</button>}
            </div>
            {readOnly && <Notice tone="warn">This is a built-in template. Press Clone to make an editable copy.</Notice>}

            <div
              ref={canvasRef}
              onDragOver={(e) => e.preventDefault()}
              onDrop={onDrop}
              className="relative panel-2 border border-default rounded-xl overflow-auto"
              style={{ height: 380, minWidth: 600, backgroundImage: "radial-gradient(var(--border) 1px, transparent 1px)", backgroundSize: "22px 22px" }}
            >
              <svg className="absolute inset-0 pointer-events-none" width="1400" height="700">
                <defs>
                  <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                    <path d="M 0 0 L 10 5 L 0 10 z" fill="var(--muted)" />
                  </marker>
                </defs>
                {draft.nodes.flatMap((target) =>
                  target.depends_on.map((depId) => {
                    const source = draft.nodes.find((n) => n.id === depId);
                    if (!source) return null;
                    const x1 = source.x + NODE_W;
                    const y1 = source.y + NODE_H / 2;
                    const x2 = target.x;
                    const y2 = target.y + NODE_H / 2;
                    const mid = (x1 + x2) / 2;
                    return (
                      <path key={`${depId}-${target.id}`} d={`M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}`}
                        fill="none" stroke="var(--muted)" strokeWidth="1.5" markerEnd="url(#arrow)" />
                    );
                  }),
                )}
              </svg>
              {draft.nodes.map((item) => (
                <div
                  key={item.id}
                  draggable={!readOnly}
                  onDragStart={(e) => {
                    const rect = (e.currentTarget as HTMLDivElement).getBoundingClientRect();
                    dragRef.current = { id: item.id, dx: e.clientX - rect.left, dy: e.clientY - rect.top };
                  }}
                  onClick={() => setSelectedNode(item.id)}
                  style={{ left: item.x, top: item.y, width: NODE_W, height: NODE_H }}
                  className={`absolute rounded-xl border p-2 cursor-pointer select-none panel ${selectedNode === item.id ? "border-[var(--accent)]" : "border-default"} ${item.type === "approval" ? "!bg-[var(--panel-2)]" : ""}`}
                  title="Click to edit. Drag to move."
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-xs font-semibold truncate">{item.title}</span>
                    <span className="badge">{item.type === "approval" ? "approval" : (item.repeat > 1 ? `x${item.repeat}` : "agent")}</span>
                  </div>
                  <div className="text-[11px] text-muted truncate mt-1">{item.type === "approval" ? "Waits for your approval" : agentName(item.agent_id)}</div>
                  <div className="text-[10px] text-muted mt-0.5">id: {item.id}</div>
                </div>
              ))}
            </div>

            <div className="grid gap-3 md:grid-cols-[1fr_260px]">
              <div className="panel-2 border border-default rounded-xl p-3">
                {!node && <div className="text-xs text-muted">Click a step to edit it. Drag steps to move them. Lines show which steps must finish first. Steps with no shared lines run in parallel.</div>}
                {node && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold">Step {node.id}</div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <label className="block">
                        <div className="text-[11px] font-semibold mb-1">Title</div>
                        <input className="input" value={node.title} disabled={readOnly} onChange={(e) => updateNode(node.id, { title: e.target.value })} />
                      </label>
                      {node.type === "agent" ? (
                        <label className="block">
                          <div className="text-[11px] font-semibold mb-1">Agent</div>
                          <select className="input" value={node.agent_id} disabled={readOnly} onChange={(e) => updateNode(node.id, { agent_id: e.target.value })}>
                            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                          </select>
                        </label>
                      ) : (
                        <div className="text-[11px] text-muted self-end pb-2">Approval steps pause the run until you press Approve.</div>
                      )}
                    </div>
                    <label className="block">
                      <div className="text-[11px] font-semibold mb-1">Instructions for this step</div>
                      <textarea className="input text-xs resize-none" rows={2} value={node.description} disabled={readOnly} onChange={(e) => updateNode(node.id, { description: e.target.value })} placeholder="What should this step do?" />
                    </label>
                    <div className="flex flex-wrap items-center gap-3">
                      <label className="inline-flex items-center gap-1.5 text-xs">
                        Repeat
                        <input className="input !w-16" type="number" min={1} max={5} value={node.repeat} disabled={readOnly} onChange={(e) => updateNode(node.id, { repeat: Math.max(1, Math.min(5, Number(e.target.value) || 1)) })} />
                      </label>
                      <button className="btn btn-sm btn-bad ml-auto" disabled={readOnly} onClick={() => removeNode(node.id)}>Delete step</button>
                    </div>
                    <div>
                      <div className="text-[11px] font-semibold mb-1">Runs after (depends on)</div>
                      <div className="flex flex-wrap gap-2">
                        {draft.nodes.filter((n) => n.id !== node.id).map((other) => (
                          <label key={other.id} className="inline-flex items-center gap-1 text-[11px]">
                            <input
                              type="checkbox"
                              disabled={readOnly}
                              checked={node.depends_on.includes(other.id)}
                              onChange={(e) => updateNode(node.id, { depends_on: e.target.checked ? [...node.depends_on, other.id] : node.depends_on.filter((d) => d !== other.id) })}
                            />
                            {other.title} <span className="text-muted">({other.id})</span>
                          </label>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
              <div className="panel-2 border border-default rounded-xl p-3 space-y-2">
                <div className="text-xs font-semibold">Run this workflow</div>
                {!project && <div className="text-[11px] text-warn">Open a project in Workspace first. The workflow runs inside that folder.</div>}
                {project && <div className="text-[11px] text-muted">Project: {project.name}</div>}
                <textarea className="input text-xs resize-none" rows={2} placeholder="What should the team do?" value={request} onChange={(e) => setRequest(e.target.value)} />
                <button className="btn btn-primary btn-sm w-full" disabled={busy || !draft.id || !project || !request.trim() || readOnly} onClick={runWorkflow} title={readOnly ? "Clone the template to run your own copy" : "Run workflow"}>
                  {busy ? "Starting…" : "Run workflow"}
                </button>
                <div className="text-[11px] text-muted">Runs on its own branch. You approve the merge at the end.</div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
