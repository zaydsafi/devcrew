import { useEffect, useState } from "react";
import { get, post, STATUS_STYLE } from "../api";
import type { Agent, AgentMessage, Project, Run, Task } from "../types";
import AgentCards from "./AgentCards";
import { Empty } from "./ui";
import { IconByName } from "./Icons";

type Props = { run: Run | null; agents: Agent[]; project?: Project | null; boardTick?: number };

const COLUMNS: { status: string; label: string }[] = [
  { status: "queued", label: "Queued" },
  { status: "running", label: "Running" },
  { status: "done", label: "Done" },
  { status: "failed", label: "Failed" },
];

export default function TaskBoard({ run, agents, project, boardTick = 0 }: Props) {
  const [messages, setMessages] = useState<AgentMessage[]>([]);
  const [chatTasks, setChatTasks] = useState<Task[]>([]);
  const [text, setText] = useState("");
  const [target, setTarget] = useState("*");
  const [busy, setBusy] = useState(false);
  const [localTick, setLocalTick] = useState(0);

  useEffect(() => {
    if (!project) { setMessages([]); return; }
    let cancelled = false;
    get<AgentMessage[]>(`/api/projects/${project.id}/board?run_id=${run?.id || ""}`)
      .then((rows) => { if (!cancelled) setMessages(rows); })
      .catch(() => { if (!cancelled) setMessages([]); });
    get<Task[]>(`/api/projects/${project.id}/chat-tasks`)
      .then((rows) => { if (!cancelled) setChatTasks(rows); })
      .catch(() => { if (!cancelled) setChatTasks([]); });
    return () => { cancelled = true; };
  }, [project?.id, run?.id, boardTick, localTick]);

  async function postMessage() {
    if (!project || !text.trim()) return;
    setBusy(true);
    try {
      await post("/api/agent-messages", { project_id: project.id, run_id: run?.id || "", to_agent: target, content: text.trim() });
      setText("");
      setLocalTick((tick) => tick + 1);
    } finally {
      setBusy(false);
    }
  }

  if (!run && !project) return <Empty title="No run yet">Start a run in the Workspace tab. Its tasks appear here, with parallel agents shown side by side.</Empty>;
  // Chat tasks that matched a run are shown as that run's tasks, so drop them here.
  const openChatTasks = chatTasks.filter((task) => !task.run_id);
  const tasks: Task[] = [...(run?.tasks || []), ...openChatTasks];

  return (
    <div className="flex-1 min-h-0 flex">
      <div className="flex-1 min-w-0 scroll p-4 space-y-4">
        {run || openChatTasks.length > 0 ? (
          <>
            {run ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="font-semibold">Task board</div>
                  <span className={`badge ${STATUS_STYLE[run.status] || ""}`}>{run.status.replace("_", " ")}</span>
                  <span className="text-xs text-muted">stage: {run.stage}</span>
                  {run.workflow && <span className="badge">workflow: {run.workflow.name}</span>}
                  <span className="text-xs text-muted">· {run.request.slice(0, 90)}</span>
                  <span className="text-xs text-muted ml-auto">{run.tokens.toLocaleString()} tokens · ${run.cost.toFixed(4)}</span>
                </div>
                {run.error && <div className="text-xs text-bad">Error: {run.error}</div>}
              </>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <div className="font-semibold">Task board</div>
                <span className="badge">from chat</span>
                <span className="text-xs text-muted">Press Start run in Chat to turn these into run tasks.</span>
              </div>
            )}
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {COLUMNS.map((column) => {
                const items = tasks.filter((t) => t.status === column.status || (column.status === "running" && ["planning", "testing", "review", "waiting"].includes(t.status)));
                return (
                  <div key={column.status} className="panel-2 border border-default rounded-xl p-2 min-h-[120px]">
                    <div className="text-xs font-semibold px-1 mb-2 flex justify-between">
                      <span>{column.label}</span>
                      <span className="text-muted">{items.length}</span>
                    </div>
                    <div className="space-y-2">
                      {items.length === 0 && <div className="text-[11px] text-muted px-1">Nothing here.</div>}
                      {items.map((task) => {
                        const agent = agents.find((a) => a.id === task.agent_id);
                        return (
                          <div key={task.id} className="card p-2">
                            <div className="flex justify-between gap-2">
                              <div className="text-xs font-semibold">{task.title}</div>
                              <span className={`badge ${STATUS_STYLE[task.status] || "text-muted"}`}>{task.status.replace("_", " ")}</span>
                            </div>
                            <div className="text-[11px] text-muted mt-1">{agent?.name || task.agent_id}{task.attempts > 1 ? ` · attempt ${task.attempts}` : ""}{task.source === "chat" ? " · from chat" : ""}</div>
                            {task.files_changed.length > 0 && <div className="text-[11px] mono mt-1 text-muted truncate">{task.files_changed.join(", ")}</div>}
                            {task.result && <div className="text-[11px] mt-1 whitespace-pre-wrap line-clamp-4">{task.result.slice(0, 400)}</div>}
                            {task.tokens > 0 && <div className="text-[11px] text-muted mt-1">{task.tokens.toLocaleString()} tokens · ${task.cost.toFixed(4)}</div>}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <Empty title="No run yet">Start a run in the Workspace tab. Its tasks appear here.</Empty>
        )}

        {project && (
          <div className="card p-3">
            <div className="text-xs font-semibold mb-2">Team messages</div>
            <div className="space-y-1 max-h-64 overflow-auto mb-2">
              {messages.length === 0 && <div className="text-[11px] text-muted">Agents post progress notes here. You can send a note to the whole team or to one agent.</div>}
              {messages.map((message) => (
                <div key={message.id} className={`text-xs rounded-lg px-2 py-1.5 ${message.from_agent === "user" ? "bg-[var(--accent)] text-white" : "panel-2 border border-default"}`}>
                  <span className="font-semibold">{message.from_agent === "user" ? "You" : (agents.find((a) => a.id === message.from_agent)?.name || message.from_agent)}</span>
                  <span className="opacity-70 inline-flex items-center gap-1"><IconByName name="arrowRight" size={10} /> {message.to_agent === "*" ? "team" : (agents.find((a) => a.id === message.to_agent)?.name || message.to_agent)}</span>
                  <div className="whitespace-pre-wrap">{message.content}</div>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <select className="input !w-auto text-xs" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Message target">
                <option value="*">Whole team</option>
                {agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name}</option>)}
              </select>
              <input className="input flex-1 min-w-[200px] text-xs" placeholder="Note for the team" value={text} onChange={(e) => setText(e.target.value)} />
              <button className="btn btn-sm btn-primary" disabled={busy || !text.trim()} onClick={postMessage}>Post</button>
            </div>
          </div>
        )}
      </div>
      <div className="w-72 border-l border-default scroll hidden lg:block">
        <AgentCards agents={agents} run={run} />
      </div>
    </div>
  );
}
