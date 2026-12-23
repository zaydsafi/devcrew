import { useState } from "react";
import type { Approval } from "../types";

type Props = { approvals: Approval[]; onDecide: (id: string, decision: "approve" | "reject") => Promise<void> };

const TITLES: Record<string, string> = {
  command: "Run a shell command in your project",
  merge: "Merge the run branch into your base branch",
  budget: "Budget limit reached",
  conflict: "Merge conflict",
};

export default function Approvals({ approvals, onDecide }: Props) {
  const [busy, setBusy] = useState<string | null>(null);
  if (approvals.length === 0) return null;

  async function decide(id: string, decision: "approve" | "reject") {
    setBusy(id);
    try {
      await onDecide(id, decision);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="p-2 space-y-2">
      {approvals.map((approval) => (
        <div key={approval.id} className="card p-3 border-[var(--warn)]">
          <div className="text-xs font-semibold text-warn">{TITLES[approval.kind] || approval.kind}</div>
          <pre className="text-[11px] mono panel-2 rounded p-2 mt-1 whitespace-pre-wrap max-h-28 overflow-auto">
            {JSON.stringify(approval.payload, null, 2)}
          </pre>
          <div className="flex gap-2 mt-2">
            <button className="btn btn-sm btn-ok" disabled={busy !== null} onClick={() => decide(approval.id, "approve")}>Approve</button>
            <button className="btn btn-sm btn-bad" disabled={busy !== null} onClick={() => decide(approval.id, "reject")}>Reject</button>
            <span className="text-[11px] text-muted self-center">Reject resets the project to the checkpoint.</span>
          </div>
        </div>
      ))}
    </div>
  );
}
