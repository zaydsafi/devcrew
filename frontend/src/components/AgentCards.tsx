import { useState } from "react";
import { STATUS_STYLE } from "../api";
import type { Agent, Run, Task } from "../types";

type Props = { agents: Agent[]; run: Run | null; onSteer?: (agentId: string, message: string) => Promise<void> };

function latestTask(tasks: Task[], agentId: string): Task | undefined {
  const list = tasks.filter((t) => t.agent_id === agentId);
  return list.length ? list[list.length - 1] : undefined;
}

export default function AgentCards({ agents, run, onSteer }: Props) {
  const [target, setTarget] = useState("*");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const tasks = run?.tasks || [];
  const active = run && ["running", "needs_approval", "paused"].includes(run.status);

  async function send() {
    if (!onSteer || !message.trim()) return;
    setBusy(true);
    try {
      await onSteer(target, message.trim());
      setMessage("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="p-3 space-y-2">
      <div className="text-xs font-semibold flex items-center justify-between">
        <span>Agents</span>
        <span className="text-muted font-normal">{run ? `${run.tokens.toLocaleString()} tokens · $${run.cost.toFixed(4)}` : "idle"}</span>
      </div>
      {agents.map((agent) => {
        const task = run ? latestTask(tasks, agent.id) : undefined;
        const status = task?.status || "idle";
        return (
          <div key={agent.id} className={`card p-2.5 ${status === "running" ? "border-[var(--accent)]" : ""}`}>
            <div className="flex items-center justify-between gap-2">
              <div className="font-semibold text-xs">{agent.name}</div>
              <span className={`badge ${STATUS_STYLE[status] || "text-muted"}`}>{status === "idle" ? "idle" : status.replace("_", " ")}</span>
            </div>
            <div className="text-[11px] text-muted mt-0.5">{agent.role}</div>
            <div className="text-[11px] mono mt-1 truncate" title={agent.model || "default model"}>{agent.model || "default model"}</div>
            {task && <div className="text-[11px] mt-1 text-muted">Task: {task.title}{task.attempts > 1 ? ` (attempt ${task.attempts})` : ""}</div>}
            {task && task.tokens > 0 && <div className="text-[11px] text-muted">{task.tokens.toLocaleString()} tokens · ${task.cost.toFixed(4)}</div>}
          </div>
        );
      })}
      {onSteer && active && (
        <div className="card p-2.5 space-y-2">
          <div className="text-xs font-semibold">Live steering</div>
          <div className="text-[11px] text-muted">Send a correction to one agent, or to all. Running agents read it on their next step.</div>
          <select className="input text-xs" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Steering target">
            <option value="*">All agents</option>
            {agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
          </select>
          <textarea className="input text-xs resize-none" rows={2} placeholder="e.g. Use pytest. Keep functions small." value={message} onChange={(e) => setMessage(e.target.value)} aria-label="Correction" />
          <button className="btn btn-sm btn-primary w-full" disabled={busy || !message.trim()} onClick={send}>{busy ? "Sending…" : "Send correction"}</button>
        </div>
      )}
    </div>
  );
}
