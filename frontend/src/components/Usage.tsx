import { useEffect, useState } from "react";
import { del, get, post } from "../api";
import { Card, Field, Notice } from "./ui";

type EvalCaseRow = { prompt: string; passed: boolean; reason: string; output: string; seconds: number };
type EvalResult = { target: string; model: string; passed: number; total: number; pass_rate: number; seconds: number; tokens: number; cost: number; cases: EvalCaseRow[] };
type EvalSuite = { id: string; name: string; description: string; case_count: number };
const DEFAULT_CASES = '[\n  {"prompt": "Explain what a Git worktree is in one sentence.", "expect": "worktree"}\n]';

type Summary = {
  totals: { calls: number; tokens: number; cost: number };
  runs: { total: number; done: number; failed: number; stopped: number; success_rate: number; avg_seconds: number };
  tasks: { total: number; done: number; failed: number };
  by_agent: { agent_id: string; calls: number; tokens: number; cost: number }[];
  by_model: { model: string; calls: number; tokens: number; cost: number }[];
  recent: { id: string; agent_id: string; model: string; prompt_tokens: number; completion_tokens: number; cost: number; created_at: string }[];
  failed_runs: { id: string; project_id: string; request: string; error: string; updated_at: string }[];
};

export default function Usage() {
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const [suites, setSuites] = useState<EvalSuite[]>([]);
  const [evalName, setEvalName] = useState("");
  const [evalDescription, setEvalDescription] = useState("");
  const [evalCases, setEvalCases] = useState(DEFAULT_CASES);
  const [evalTargets, setEvalTargets] = useState<Record<string, string>>({});
  const [evalRuns, setEvalRuns] = useState<Record<string, EvalResult[]>>({});
  const [evalError, setEvalError] = useState("");
  const [evalBusy, setEvalBusy] = useState<string | null>(null);

  async function loadSuites() {
    try {
      setSuites(await get<EvalSuite[]>("/api/evals/suites"));
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    get<Summary>("/api/usage/summary").then(setData).catch((err) => setError(String(err.message || err)));
    loadSuites();
  }, []);

  async function createSuite() {
    setEvalError("");
    let cases: unknown;
    try {
      cases = JSON.parse(evalCases);
    } catch {
      setEvalError("Cases must be valid JSON: a list of {prompt, expect?, expect_json?} objects.");
      return;
    }
    if (!Array.isArray(cases) || cases.length === 0) {
      setEvalError("Add at least one case to the suite.");
      return;
    }
    setEvalBusy("create");
    try {
      await post("/api/evals/suites", { name: evalName.trim(), description: evalDescription.trim(), cases });
      setEvalName(""); setEvalDescription(""); setEvalCases(DEFAULT_CASES);
      await loadSuites();
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvalBusy(null);
    }
  }

  async function runSuite(id: string) {
    const targets = (evalTargets[id] || "").split(/[,\n]+/).map((item) => item.trim()).filter(Boolean);
    if (targets.length === 0) {
      setEvalError("Enter at least one target: a model id or agent:<agent id>. In Demo mode use fake/demo.");
      return;
    }
    setEvalError("");
    setEvalBusy(id);
    try {
      const result = await post<{ results: EvalResult[] }>(`/api/evals/suites/${id}/run`, { targets });
      setEvalRuns((prev) => ({ ...prev, [id]: result.results }));
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvalBusy(null);
    }
  }

  async function deleteSuite(id: string) {
    try {
      await del(`/api/evals/suites/${id}`);
      await loadSuites();
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    }
  }

  if (error) return <div className="p-4"><Notice tone="bad">{error}</Notice></div>;
  if (!data) return <div className="p-4"><Notice>Loading usage…</Notice></div>;

  const taskRate = data.tasks.total ? Math.round((100 * data.tasks.done) / data.tasks.total) : 0;

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-5xl mx-auto space-y-4">
        <h2 className="font-semibold">Usage, cost and quality</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card title="Model calls"><div className="text-2xl font-bold">{data.totals.calls}</div></Card>
          <Card title="Tokens"><div className="text-2xl font-bold">{data.totals.tokens.toLocaleString()}</div></Card>
          <Card title="Estimated cost"><div className="text-2xl font-bold">${data.totals.cost.toFixed(4)}</div></Card>
          <Card title="Run success rate"><div className="text-2xl font-bold">{data.runs.success_rate}%</div><div className="text-xs text-muted">{data.runs.done} done · {data.runs.failed} failed · {data.runs.total} total</div></Card>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Card title="Average run time"><div className="text-xl font-bold">{data.runs.avg_seconds}s</div><div className="text-xs text-muted">Finished runs</div></Card>
          <Card title="Task success rate"><div className="text-xl font-bold">{taskRate}%</div><div className="text-xs text-muted">{data.tasks.done} done · {data.tasks.failed} failed · {data.tasks.total} tasks</div></Card>
          <Card title="Stopped runs"><div className="text-xl font-bold">{data.runs.stopped}</div><div className="text-xs text-muted">Stopped or rejected by you, or reset with undo</div></Card>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <Card title="By agent">
            <table className="w-full text-xs">
              <thead><tr className="text-muted text-left"><th>Agent</th><th>Calls</th><th>Tokens</th><th>Cost</th></tr></thead>
              <tbody>
                {data.by_agent.length === 0 && <tr><td colSpan={4} className="text-muted py-2">No usage yet.</td></tr>}
                {data.by_agent.map((row) => (
                  <tr key={row.agent_id} className="border-t border-default"><td className="py-1">{row.agent_id}</td><td>{row.calls}</td><td>{row.tokens.toLocaleString()}</td><td>${row.cost.toFixed(4)}</td></tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Card title="By model">
            <table className="w-full text-xs">
              <thead><tr className="text-muted text-left"><th>Model</th><th>Calls</th><th>Tokens</th><th>Cost</th></tr></thead>
              <tbody>
                {data.by_model.length === 0 && <tr><td colSpan={4} className="text-muted py-2">No usage yet.</td></tr>}
                {data.by_model.map((row) => (
                  <tr key={row.model} className="border-t border-default"><td className="py-1 mono break-all">{row.model}</td><td>{row.calls}</td><td>{row.tokens.toLocaleString()}</td><td>${row.cost.toFixed(4)}</td></tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
        <Card title="Recent failures">
          {data.failed_runs.length === 0 && <div className="text-xs text-muted">No failed runs. Good.</div>}
          {data.failed_runs.map((run) => (
            <div key={run.id} className="text-xs border-t border-default py-2">
              <div className="font-semibold">{run.request.slice(0, 100)}</div>
              <div className="text-bad whitespace-pre-wrap break-words">{run.error}</div>
              <div className="text-muted">{run.updated_at}</div>
            </div>
          ))}
        </Card>
        <Card title="Recent calls">
          {data.recent.length === 0 && <div className="text-xs text-muted">No calls yet.</div>}
          {data.recent.map((row) => (
            <div key={row.id} className="text-xs border-t border-default py-1 flex flex-wrap gap-2">
              <span className="text-muted">{row.created_at}</span><span>{row.agent_id}</span><span className="mono text-muted">{row.model}</span>
              <span className="ml-auto">{row.prompt_tokens + row.completion_tokens} tok · ${row.cost.toFixed(4)}</span>
            </div>
          ))}
        </Card>

        <Card title="Evaluation suites: score models and agents">
          <p className="text-xs text-muted mb-2">
            A suite is a list of cases. Each case has a prompt and optional <span className="mono">expect</span> (text that must appear)
            or <span className="mono">expect_json: true</span>. Run the same suite on models (<span className="mono">openrouter/...</span>)
            or agents (<span className="mono">agent:reviewer</span>) and compare pass rate, time, tokens and cost. In Demo mode use <span className="mono">fake/demo</span>.
          </p>
          {evalError && <Notice tone="bad">{evalError}</Notice>}
          <div className="grid gap-3 md:grid-cols-2 mt-2">
            <div className="panel-2 border border-default rounded-lg p-3 space-y-2">
              <div className="text-xs font-semibold">New suite</div>
              <Field label="Name"><input className="input" value={evalName} onChange={(e) => setEvalName(e.target.value)} /></Field>
              <Field label="Description (optional)"><input className="input" value={evalDescription} onChange={(e) => setEvalDescription(e.target.value)} /></Field>
              <Field label="Cases (JSON list)" hint='Each case: {"prompt": "...", "expect": "text", "expect_json": false}'>
                <textarea className="input mono text-xs resize-y" rows={5} value={evalCases} onChange={(e) => setEvalCases(e.target.value)} />
              </Field>
              <button className="btn btn-sm btn-primary" disabled={!evalName.trim() || evalBusy !== null} onClick={createSuite}>{evalBusy === "create" ? "Saving…" : "Create suite"}</button>
            </div>
            <div className="space-y-3">
              {suites.length === 0 && <div className="text-xs text-muted">No evaluation suites yet.</div>}
              {suites.map((suite) => (
                <div key={suite.id} className="panel-2 border border-default rounded-lg p-3 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-sm">{suite.name}</span>
                    <span className="badge">{suite.case_count} case(s)</span>
                    <button className="btn btn-sm btn-bad ml-auto" onClick={() => deleteSuite(suite.id)}>Delete</button>
                  </div>
                  {suite.description && <div className="text-xs text-muted">{suite.description}</div>}
                  <div className="flex gap-2">
                    <input className="input mono text-xs flex-1" placeholder="Targets: fake/demo, openrouter/..., agent:reviewer" value={evalTargets[suite.id] || ""} onChange={(e) => setEvalTargets((prev) => ({ ...prev, [suite.id]: e.target.value }))} />
                    <button className="btn btn-sm btn-primary" disabled={evalBusy !== null} onClick={() => runSuite(suite.id)}>{evalBusy === suite.id ? "Running…" : "Run suite"}</button>
                  </div>
                  {(evalRuns[suite.id] || []).map((result) => (
                    <div key={result.target} className="border-t border-default pt-2 text-xs space-y-1">
                      <div className="flex flex-wrap gap-2">
                        <span className="font-semibold mono">{result.target}</span>
                        <span className={result.pass_rate >= 100 ? "text-ok" : result.pass_rate > 0 ? "text-warn" : "text-bad"}>{result.passed}/{result.total} passed ({result.pass_rate}%)</span>
                        <span className="text-muted">{result.seconds}s · {result.tokens} tok · ${result.cost.toFixed(4)}</span>
                      </div>
                      {result.cases.map((item, index) => (
                        <div key={index} className="text-[11px] text-muted flex flex-wrap gap-2">
                          <span className={item.passed ? "text-ok" : "text-bad"}>{item.passed ? "PASS" : "FAIL"}</span>
                          <span className="truncate max-w-[260px]" title={item.prompt}>{item.prompt}</span>
                          {!item.passed && <span className="text-bad">{item.reason}</span>}
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
