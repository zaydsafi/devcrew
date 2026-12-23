import { useState } from "react";
import type { Run } from "../types";
import type { LogLine } from "../App";
import TerminalLog from "./TerminalLog";

type Props = { logs: LogLine[]; run: Run | null };

export default function LogPanel({ logs, run }: Props) {
  const [tab, setTab] = useState<"logs" | "tests">("logs");
  const [open, setOpen] = useState(true);
  const tests = run?.tests || [];

  return (
    <div className="border-t border-default panel shrink-0">
      <div className="flex items-center gap-1 px-2 py-1">
        <button className={`btn btn-sm ${tab === "logs" ? "btn-primary" : ""}`} onClick={() => { setTab("logs"); setOpen(true); }}>Logs</button>
        <button className={`btn btn-sm ${tab === "tests" ? "btn-primary" : ""}`} onClick={() => { setTab("tests"); setOpen(true); }}>Test results ({tests.length})</button>
        <button className="btn btn-sm ml-auto" onClick={() => setOpen(!open)}>{open ? "Hide" : "Show"}</button>
      </div>
      {open && (
        <div className={`mono text-[11px] panel-2 border-t border-default h-36 ${tab === "logs" ? "p-1" : "scroll p-2"}`}>
          {tab === "logs" && <TerminalLog lines={logs} />}
          {tab === "tests" && (
            <>
              {tests.length === 0 && <div className="text-muted">No test command has run yet.</div>}
              {tests.map((test) => (
                <div key={test.id} className="mb-2">
                  <div className={test.passed ? "text-ok" : "text-bad"}>{test.passed ? "PASS" : "FAIL"} · {test.command}</div>
                  <pre className="whitespace-pre-wrap text-muted">{test.output.slice(-1200)}</pre>
                </div>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
