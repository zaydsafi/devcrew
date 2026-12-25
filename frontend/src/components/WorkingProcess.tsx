import type { Agent, Run, Task } from "../types";
import { IconByName } from "./Icons";

const STAGES: { id: string; label: string }[] = [
  { id: "start", label: "Start" },
  { id: "device", label: "Device" },
  { id: "requirements", label: "Requirements" },
  { id: "design", label: "Design" },
  { id: "plan", label: "Plan" },
  { id: "coders", label: "Code" },
  { id: "merge", label: "Merge" },
  { id: "testing", label: "Test" },
  { id: "review", label: "Review" },
  { id: "security", label: "Security" },
  { id: "docs", label: "Docs" },
  { id: "approval", label: "Approval" },
  { id: "finish", label: "Finish" },
];

function stageIndex(stage: string): number {
  if (stage === "plan_gate") return STAGES.findIndex((s) => s.id === "plan");
  if (stage === "debug") return STAGES.findIndex((s) => s.id === "testing");
  if (stage === "workflow") return STAGES.findIndex((s) => s.id === "coders");
  const i = STAGES.findIndex((s) => s.id === stage);
  return i >= 0 ? i : 0;
}

type Props = { run: Run | null; agents?: Agent[] };

export default function WorkingProcess({ run, agents = [] }: Props) {
  if (!run) {
    return (
      <div className="card p-3">
        <div className="text-xs font-semibold mb-1">Working process</div>
        <div className="text-[11px] text-muted">No run yet. Start a run to see live progress here.</div>
      </div>
    );
  }
  const active = ["running", "needs_approval", "paused", "stopping"].includes(run.status);
  const current = stageIndex(run.stage);
  const failed = run.status === "failed";
  const done = run.status === "done";
  const progress = done ? 100 : Math.round(((current + (active ? 0.5 : 1)) / STAGES.length) * 100);

  return (
    <div className="card p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="text-xs font-semibold flex items-center gap-1.5">
          <IconByName name={active ? "refresh" : done ? "check" : failed ? "alert" : "play"} size={13} />
          Working process
        </div>
        <span className={`badge ${failed ? "text-bad" : done ? "text-ok" : "text-warn"}`}>{run.status.replace("_", " ")}</span>
      </div>
      <div className="text-[11px] text-muted truncate" title={run.request}>{run.request.slice(0, 80)}</div>
      <div className="h-1.5 rounded-full bg-[var(--panel-2)] overflow-hidden">
        <div
          className={`h-full rounded-full transition-all ${failed ? "bg-[var(--bad)]" : done ? "bg-[var(--ok)]" : "bg-[var(--accent)]"}`}
          style={{ width: `${Math.min(100, Math.max(2, progress))}%` }}
        />
      </div>
      <div className="flex flex-wrap gap-1">
        {STAGES.map((stage, index) => {
          const isDone = index < current || done;
          const isCurrent = index === current && !done && !failed;
          return (
            <span
              key={stage.id}
              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] border ${
                isCurrent
                  ? "bg-[var(--accent)] text-white border-[var(--accent)]"
                  : isDone
                  ? "bg-[var(--panel-2)] text-[var(--ok)] border-[var(--border)]"
                  : failed && index === current
                  ? "bg-[var(--panel-2)] text-[var(--bad)] border-[var(--bad)]"
                  : "bg-transparent text-muted border-[var(--border)]"
              }`}
            >
              {isDone && <IconByName name="check" size={9} />}
              {isCurrent && <IconByName name="refresh" size={9} />}
              {stage.label}
            </span>
          );
        })}
      </div>
      {run.devices && run.devices.length > 0 && (
        <div className="space-y-1 pt-1 border-t border-default">
          <div className="text-[10px] font-semibold text-muted">Device actions</div>
          {run.devices.map((item) => (
            <div key={item.id} className="px-1.5 py-1 rounded text-[10px] border border-[var(--border)] bg-[var(--panel-2)] space-y-0.5">
              <div className="flex items-center gap-1.5">
                <IconByName name={item.status === "done" ? "check" : "refresh"} size={10} />
                <span className="font-semibold truncate">{item.device_name || item.device_id}</span>
                <span className="text-muted">{item.device_kind || "device"}</span>
                <span className="mono truncate">{item.action}</span>
                <span className={`badge ml-auto ${item.status === "done" ? "text-ok" : "text-warn"}`}>{item.status}</span>
              </div>
              <div className="text-muted break-words">{item.result || "No result yet. The device gets the command on its next poll."}</div>
            </div>
          ))}
        </div>
      )}
      {run.tasks && run.tasks.length > 0 && (
        <div className="space-y-1 pt-1 border-t border-default">
          <div className="text-[10px] font-semibold text-muted">Tasks</div>
          {(run.tasks as Task[])
            .slice()
            .sort((a, b) => (a.order_index ?? 0) - (b.order_index ?? 0))
            .map((task) => {
              const agent = agents.find((a) => a.id === task.agent_id);
              const status = task.status || "queued";
              const isActive = status === "running" || status === "testing" || status === "review";
              const isFailed = status === "failed";
              const isDone = status === "done";
              return (
                <div
                  key={task.id}
                  className={`flex items-center gap-1.5 px-1.5 py-1 rounded text-[10px] border ${
                    isActive
                      ? "bg-[var(--accent)]/10 border-[var(--accent)]"
                      : isFailed
                      ? "bg-[var(--bad)]/10 border-[var(--bad)]"
                      : isDone
                      ? "bg-[var(--panel-2)] border-[var(--border)]"
                      : "bg-transparent border-[var(--border)]"
                  }`}
                >
                  <IconByName
                    name={isActive ? "refresh" : isFailed ? "alert" : isDone ? "check" : "play"}
                    size={10}
                  />
                  <span className={`truncate flex-1 ${isActive ? "font-semibold" : ""}`}>{task.title}</span>
                  <span className="text-muted truncate max-w-[70px]" title={agent?.name || task.agent_id}>
                    {agent?.name || task.agent_id}
                  </span>
                  <span className={`badge ${isFailed ? "text-bad" : isActive ? "text-warn" : isDone ? "text-ok" : "text-muted"}`}>
                    {status.replace("_", " ")}
                  </span>
                </div>
              );
            })}
        </div>
      )}
      {run.stage && <div className="text-[10px] text-muted">Stage: {run.stage.replace("_", " ")}</div>}
    </div>
  );
}
