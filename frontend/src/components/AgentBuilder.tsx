import { useEffect, useRef, useState } from "react";
import { del, get, post, put } from "../api";
import type { Agent } from "../types";
import { Notice } from "./ui";

const ALL_TOOLS = [
  { id: "read_file", label: "Read files" },
  { id: "list_files", label: "List files" },
  { id: "search_code", label: "Search code" },
  { id: "write_file", label: "Write files" },
  { id: "run_command", label: "Run commands" },
];

type Form = {
  name: string; role: string; system_prompt: string; model: string; fallback_model: string;
  output: string; tools: string[]; enabled: boolean;
};

const EMPTY: Form = { name: "", role: "", system_prompt: "", model: "", fallback_model: "", output: "text", tools: ["read_file", "list_files"], enabled: true };

type Props = { agents: Agent[]; onChanged: () => Promise<void> | void };

export default function AgentBuilder({ agents, onChanged }: Props) {
  const [selectedId, setSelectedId] = useState<string>("");
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState<Form>(EMPTY);
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [tryInput, setTryInput] = useState("");
  const [tryAnswer, setTryAnswer] = useState("");
  const [trying, setTrying] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!selectedId && agents.length > 0 && !creating) {
      const first = agents[0];
      setSelectedId(first.id);
      setForm(fromAgent(first));
    }
  }, [agents]);

  function fromAgent(agent: Agent): Form {
    return {
      name: agent.name, role: agent.role, system_prompt: agent.system_prompt, model: agent.model || "",
      fallback_model: agent.fallback_model || "", output: agent.output || "text", tools: agent.tools || [],
      enabled: agent.enabled !== false,
    };
  }

  function select(agent: Agent) {
    setCreating(false);
    setSelectedId(agent.id);
    setForm(fromAgent(agent));
    setMessage(null);
  }

  function startNew() {
    setCreating(true);
    setSelectedId("");
    setForm(EMPTY);
    setMessage(null);
  }

  function toggleTool(tool: string) {
    setForm((prev) => ({ ...prev, tools: prev.tools.includes(tool) ? prev.tools.filter((t) => t !== tool) : [...prev.tools, tool] }));
  }

  async function save() {
    setBusy(true);
    setMessage(null);
    try {
      const body = { ...form, permissions: { can_write_files: form.tools.includes("write_file"), can_run_commands: form.tools.includes("run_command") } };
      if (creating) {
        const created = await post<Agent>("/api/agents", body);
        await onChanged();
        setCreating(false);
        setSelectedId(created.id);
        setForm(fromAgent(created));
        setMessage({ tone: "ok", text: `Created agent "${created.name}".` });
      } else {
        const updated = await put<Agent>(`/api/agents/${selectedId}`, body);
        await onChanged();
        setForm(fromAgent(updated));
        setMessage({ tone: "ok", text: `Saved "${updated.name}".` });
      }
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  async function setEnabled(enabled: boolean) {
    if (!selectedId) return;
    setForm((prev) => ({ ...prev, enabled }));
    try {
      await put(`/api/agents/${selectedId}`, { enabled });
      await onChanged();
      setMessage({ tone: "ok", text: enabled ? "The agent is on." : "The agent is off. Runs skip it." });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function tryAgent() {
    if (!selectedId || !tryInput.trim()) return;
    setTrying(true);
    setTryAnswer("");
    try {
      const result = await post<{ answer: string; model: string; tokens: number }>(`/api/agents/${selectedId}/test`, { input: tryInput.trim() });
      setTryAnswer(`${result.answer}\n\n— ${result.model} · ${result.tokens} tokens`);
    } catch (err) {
      setTryAnswer(`The test failed: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setTrying(false);
    }
  }

  async function clone() {
    if (!selectedId) return;
    try {
      const copy = await post<Agent>(`/api/agents/${selectedId}/clone`);
      await onChanged();
      setCreating(false);
      setSelectedId(copy.id);
      setForm(fromAgent(copy));
      setMessage({ tone: "ok", text: `Cloned as "${copy.name}".` });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function remove() {
    if (!selectedId) return;
    try {
      await del(`/api/agents/${selectedId}`);
      await onChanged();
      setSelectedId("");
      setCreating(false);
      setForm(EMPTY);
      setMessage({ tone: "ok", text: "Agent deleted." });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function exportAll() {
    try {
      const data = await get("/api/agents/export");
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "devcrew-agents.json";
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  async function importFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const list = Array.isArray(parsed) ? parsed : parsed.agents;
      if (!Array.isArray(list) || list.length === 0) throw new Error("The file has no agents list.");
      const created = await post<Agent[]>("/api/agents/import", { agents: list });
      await onChanged();
      setMessage({ tone: "ok", text: `Imported ${created.length} agent(s).` });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      event.target.value = "";
    }
  }

  return (
    <div className="flex gap-4 min-h-0">
      <div className="w-56 shrink-0 space-y-2">
        <div className="flex flex-wrap gap-1">
          <button className="btn btn-sm btn-primary" onClick={startNew}>New agent</button>
          <button className="btn btn-sm" onClick={clone} disabled={!selectedId}>Clone</button>
          <button className="btn btn-sm" onClick={exportAll}>Export</button>
          <button className="btn btn-sm" onClick={() => fileRef.current?.click()}>Import</button>
          <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={importFile} />
        </div>
        <div className="space-y-1 max-h-[520px] overflow-auto">
          {agents.map((agent) => (
            <button
              key={agent.id}
              onClick={() => select(agent)}
              className={`w-full text-left px-2 py-1.5 rounded-lg border text-xs ${selectedId === agent.id && !creating ? "border-[var(--accent)] panel" : "border-transparent hover:bg-[var(--panel-2)]"}`}
            >
              <div className="font-semibold">{agent.name}</div>
              <div className="text-[11px] text-muted flex items-center gap-1">
                {agent.builtin ? <span className="badge">built-in</span> : <span className="badge text-ok">custom</span>}
                {agent.enabled === false && <span className="badge text-bad">off</span>}
                <span className="truncate">{agent.role}</span>
              </div>
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 min-w-0 panel-2 border border-default rounded-xl p-3 space-y-3">
        {message && <Notice tone={message.tone}>{message.text}</Notice>}
        {!creating && !selectedId && <Notice>Pick an agent on the left, or create a new one.</Notice>}
        {(creating || selectedId) && (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="block">
                <div className="text-xs font-semibold mb-1">Name</div>
                <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Test writer" />
              </label>
              <label className="block">
                <div className="text-xs font-semibold mb-1">Role</div>
                <input className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} placeholder="Short role shown on the agent card" />
              </label>
            </div>
            <label className="block">
              <div className="text-xs font-semibold mb-1">Instructions</div>
              <textarea className="input resize-y mono text-xs" rows={7} value={form.system_prompt} onChange={(e) => setForm({ ...form, system_prompt: e.target.value })} placeholder="Tell the agent how to work, what to return, and what not to do." />
            </label>
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="block">
                <div className="text-xs font-semibold mb-1">Model</div>
                <input className="input mono text-xs" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="empty = default" />
              </label>
              <label className="block">
                <div className="text-xs font-semibold mb-1">Fallback model</div>
                <input className="input mono text-xs" value={form.fallback_model} onChange={(e) => setForm({ ...form, fallback_model: e.target.value })} placeholder="used on errors" />
              </label>
              <label className="block">
                <div className="text-xs font-semibold mb-1">Output format</div>
                <select className="input" value={form.output} onChange={(e) => setForm({ ...form, output: e.target.value })}>
                  <option value="text">Text (notes, reports)</option>
                  <option value="files">Files (JSON with file contents)</option>
                  <option value="docs">Documentation (JSON with README)</option>
                  <option value="plan">Plan (JSON task graph)</option>
                </select>
              </label>
            </div>
            <div>
              <div className="text-xs font-semibold mb-1">Tools and permissions</div>
              <div className="flex flex-wrap gap-3">
                {ALL_TOOLS.map((tool) => (
                  <label key={tool.id} className="inline-flex items-center gap-1.5 text-xs">
                    <input type="checkbox" checked={form.tools.includes(tool.id)} onChange={() => toggleTool(tool.id)} />
                    {tool.label}
                  </label>
                ))}
              </div>
              <div className="text-[11px] text-muted mt-1">Agents can always only touch the selected project folder. Commands still need approval unless you turn that off.</div>
            </div>
            {!creating && selectedId && (
              <label className="inline-flex items-center gap-2 text-xs panel-2 border border-default rounded-lg px-3 py-2">
                <input type="checkbox" checked={form.enabled} onChange={(e) => setEnabled(e.target.checked)} />
                Agent is on
                <span className="text-[11px] text-muted">Turn this off to keep the agent but leave it out of runs.</span>
              </label>
            )}
            {!creating && selectedId && (
              <div className="panel-2 border border-default rounded-lg p-3 space-y-2">
                <div className="text-xs font-semibold">Try this agent</div>
                <textarea
                  className="input text-xs resize-y"
                  rows={3}
                  placeholder="Write a small task and see the answer. No files change."
                  value={tryInput}
                  onChange={(e) => setTryInput(e.target.value)}
                />
                <div className="flex items-center gap-2">
                  <button className="btn btn-sm btn-primary" disabled={trying || !tryInput.trim()} onClick={tryAgent}>
                    {trying ? "The model is answering…" : "Run test"}
                  </button>
                  <span className="text-[11px] text-muted">Uses this agent's model and instructions.</span>
                </div>
                {tryAnswer && <pre className="text-[11px] mono whitespace-pre-wrap panel rounded p-2 max-h-64 overflow-auto">{tryAnswer}</pre>}
              </div>
            )}
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-primary" disabled={busy || !form.name.trim() || !form.role.trim() || !form.system_prompt.trim()} onClick={save}>
                {busy ? "Saving…" : creating ? "Create agent" : "Save changes"}
              </button>
              {!creating && selectedId && (
                <button className="btn btn-bad" onClick={remove} disabled={busy || Boolean(agents.find((a) => a.id === selectedId)?.builtin)} title="Built-in agents cannot be deleted">
                  Delete
                </button>
              )}
              {!creating && agents.find((a) => a.id === selectedId)?.builtin === 1 && (
                <span className="text-[11px] text-muted self-center">Built-in agents can be edited but not deleted. Use Clone to make your own copy.</span>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
