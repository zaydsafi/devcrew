import { useState } from "react";
import { post } from "../api";
import { Notice } from "./ui";

type Result = { model: string; output: string; seconds: number; tokens: number; cost: number; error: string; has_code: boolean };

export default function Compare() {
  const [request, setRequest] = useState("");
  const [models, setModels] = useState("fake/demo-a\nfake/demo-b");
  const [results, setResults] = useState<Result[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run() {
    const list = models.split(/\s+/).map((m) => m.trim()).filter(Boolean).slice(0, 4);
    if (!request.trim() || list.length === 0) return;
    setBusy(true);
    setError("");
    setResults(null);
    try {
      const data = await post<{ results: Result[] }>("/api/compare", { request: request.trim(), models: list });
      setResults(data.results);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const best = results ? Math.min(...results.filter((r) => !r.error).map((r) => r.seconds)) : 0;

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-6xl mx-auto space-y-3">
        <h2 className="font-semibold">Compare</h2>
        <p className="text-xs text-muted">
          Give the same task to several models. DevCrew runs them at the same time and shows speed, tokens, cost and whether the reply contains files.
        </p>
        <textarea className="input resize-none" rows={3} placeholder="Task, e.g. Write a Python function that checks if a string is a palindrome, with tests." value={request} onChange={(e) => setRequest(e.target.value)} />
        <textarea className="input resize-none mono text-xs" rows={2} placeholder="Model ids, one per line (up to 4)" value={models} onChange={(e) => setModels(e.target.value)} />
        <div className="flex gap-2 items-center">
          <button className="btn btn-primary" disabled={busy || !request.trim()} onClick={run}>{busy ? "Running…" : "Compare"}</button>
          <span className="text-xs text-muted">Tip: turn on Demo mode in Settings to try this offline with fake models.</span>
        </div>
        {error && <Notice tone="bad">{error}</Notice>}
        {results && (
          <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.min(results.length, 4)}, minmax(0, 1fr))` }}>
            {results.map((result) => (
              <div key={result.model} className="card p-3 min-w-0">
                <div className="text-xs font-semibold mono break-all">{result.model}</div>
                {result.error ? (
                  <div className="text-xs text-bad mt-2">{result.error}</div>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-1 mt-2">
                      <span className="badge">{result.seconds}s</span>
                      {result.seconds === best && <span className="badge text-ok">fastest</span>}
                      {result.has_code && <span className="badge text-ok">files</span>}
                      <span className="badge">{result.tokens} tok</span>
                      <span className="badge">${result.cost.toFixed(4)}</span>
                    </div>
                    <pre className="text-[11px] mono whitespace-pre-wrap mt-2 max-h-80 overflow-auto panel-2 rounded p-2">{result.output.slice(0, 6000)}</pre>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
