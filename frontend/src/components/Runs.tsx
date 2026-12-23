import { useEffect, useState } from "react";
import { get, timeAgo } from "../api";
import type { Project, Run } from "../types";
import { Empty, Notice } from "./ui";

type Props = { project: Project | null; onOpenRun: (runId: string) => void };

export default function Runs({ project, onOpenRun }: Props) {
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [replay, setReplay] = useState<{ runId: string; events: any[] } | null>(null);

  useEffect(() => {
    if (!project) return;
    setLoading(true);
    setError("");
    get<Run[]>(`/api/runs?project_id=${project.id}`)
      .then(setRuns)
      .catch((err) => setError(String(err.message || err)))
      .finally(() => setLoading(false));
  }, [project?.id]);

  async function loadEvents(runId: string) {
    if (replay?.runId === runId) {
      setReplay(null);
      return;
    }
    try {
      const events = await get<any[]>(`/api/runs/${runId}/events`);
      setReplay({ runId, events });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!project) return <Empty title="No project open">Open a project to see its run history.</Empty>;

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-4xl mx-auto space-y-3">
        <h2 className="font-semibold">Run history</h2>
        {error && <Notice tone="bad">{error}</Notice>}
        {loading && <Notice>Loading runs…</Notice>}
        {!loading && runs.length === 0 && <Notice>No runs yet for this project. Start one in the Workspace tab.</Notice>}
        {runs.map((run) => (
          <div key={run.id} className="card p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-sm">{run.request.slice(0, 100)}</span>
              <span className="badge">{run.status}</span>
              <span className="text-xs text-muted ml-auto">{timeAgo(run.created_at)}</span>
            </div>
            <div className="text-xs text-muted mt-1">
              Stage: {run.stage} · {run.tokens.toLocaleString()} tokens · ${run.cost.toFixed(4)} · {run.mode}
            </div>
            {run.error && <div className="text-xs text-bad mt-1">{run.error}</div>}
            <div className="flex gap-2 mt-2">
              <button className="btn btn-sm" onClick={() => onOpenRun(run.id)}>Open</button>
              <button className="btn btn-sm" onClick={() => loadEvents(run.id)}>{replay?.runId === run.id ? "Hide replay" : "Replay events"}</button>
            </div>
            {replay?.runId === run.id && (
              <div className="mt-2 panel-2 border border-default rounded-lg p-2 max-h-64 overflow-auto mono text-[11px] space-y-0.5">
                {replay.events.length === 0 && <div className="text-muted">No events stored.</div>}
                {replay.events.map((event) => (
                  <div key={event.id}>
                    <span className="text-muted">{event.created_at}</span> <span className="font-semibold">{event.type}</span>{" "}
                    <span className="text-muted break-all">{JSON.stringify(event.payload).slice(0, 220)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
