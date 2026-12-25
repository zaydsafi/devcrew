import { useEffect, useState } from "react";
import { del, get, post, put } from "../api";
import type { Project } from "../types";
import { Card, Field, Notice } from "./ui";

type Schedule = {
  id: string; project_id: string; request: string; interval_minutes: number; enabled: number;
  last_run: string | null; next_run: string | null; mode: string; workflow_id: string;
  last_error: string; last_status: string;
  at_time?: string; max_retries?: number; retry_count?: number; last_run_id?: string; then_request?: string;
};
type Trigger = {
  id: string; project_id: string; branch: string; request: string; mode: string; workflow_id: string;
  enabled: number; last_sha: string; check_minutes: number; last_check: string | null; last_error: string;
};
type WebhookRow = { id: string; url: string; events: string; enabled: number; created_at: string };
type WorkflowRow = { id: string; name: string; builtin: number };

type Props = { projects: Project[]; project: Project | null };

export default function Automation({ projects, project }: Props) {
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [triggers, setTriggers] = useState<Trigger[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookRow[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowRow[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const [schProject, setSchProject] = useState(project?.id || "");
  const [schRequest, setSchRequest] = useState("");
  const [schInterval, setSchInterval] = useState(60);
  const [schMode, setSchMode] = useState("act");
  const [schWorkflow, setSchWorkflow] = useState("");
  const [schAtTime, setSchAtTime] = useState("");
  const [schRetries, setSchRetries] = useState(0);
  const [schThen, setSchThen] = useState("");

  const [trgProject, setTrgProject] = useState(project?.id || "");
  const [trgBranch, setTrgBranch] = useState("main");
  const [trgRequest, setTrgRequest] = useState("Review the new commit {sha} on {branch}");
  const [trgMode, setTrgMode] = useState("act");
  const [trgWorkflow, setTrgWorkflow] = useState("");
  const [trgMinutes, setTrgMinutes] = useState(5);

  const [hookUrl, setHookUrl] = useState("");
  const [hookEvents, setHookEvents] = useState("*");

  async function load() {
    try {
      const [s, t, w, f] = await Promise.all([
        get<Schedule[]>("/api/schedules"), get<Trigger[]>("/api/triggers"),
        get<WebhookRow[]>("/api/webhooks"), get<WorkflowRow[]>("/api/workflows"),
      ]);
      setSchedules(s); setTriggers(t); setWebhooks(w); setWorkflows(f);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => { load(); }, [project?.id]);
  useEffect(() => {
    if (project?.id) {
      setSchProject((prev) => prev || project.id);
      setTrgProject((prev) => prev || project.id);
    }
  }, [project?.id]);

  function fail(err: unknown) { setError(err instanceof Error ? err.message : String(err)); setNotice(""); }
  function ok(text: string) { setNotice(text); setError(""); }
  const projectName = (id: string) => projects.find((p) => p.id === id)?.name || id.slice(0, 8);

  async function act(key: string, fn: () => Promise<void>) {
    setBusy(key);
    try { await fn(); } catch (err) { fail(err); } finally { setBusy(null); }
  }

  async function addSchedule() {
    await act("add-schedule", async () => {
      await post("/api/schedules", {
        project_id: schProject, request: schRequest.trim(), interval_minutes: Number(schInterval),
        mode: schMode, workflow_id: schMode === "workflow" ? schWorkflow : "",
        at_time: schAtTime.trim(), max_retries: Number(schRetries) || 0, then_request: schThen.trim(),
      });
      setSchRequest("");
      setSchThen("");
      await load();
      ok("Schedule created. It runs in the background when it is due.");
    });
  }

  async function toggleSchedule(row: Schedule) {
    await act(`sch-${row.id}`, async () => {
      await put(`/api/schedules/${row.id}`, { enabled: !row.enabled });
      await load();
    });
  }

  async function setAllSchedules(enabled: boolean) {
    await act("all-schedules", async () => {
      for (const row of schedules) {
        if (Boolean(row.enabled) !== enabled) await put(`/api/schedules/${row.id}`, { enabled });
      }
      await load();
      ok(enabled ? "All schedules are on." : "All schedules are paused.");
    });
  }

  async function duplicateSchedule(row: Schedule) {
    await act(`copy-${row.id}`, async () => {
      await post("/api/schedules", {
        project_id: row.project_id, request: `Copy of ${row.request}`.slice(0, 400),
        interval_minutes: row.interval_minutes, mode: row.mode, workflow_id: row.workflow_id || "", enabled: false,
      });
      await load();
      ok("Schedule copied. It starts paused, so check it first.");
    });
  }

  async function runScheduleNow(row: Schedule) {
    await act(`run-${row.id}`, async () => {
      const result = await post<{ run_id: string }>(`/api/schedules/${row.id}/run-now`);
      await load();
      ok(`Started run ${result.run_id.slice(0, 8)}.`);
    });
  }

  async function deleteSchedule(row: Schedule) {
    await act(`del-${row.id}`, async () => { await del(`/api/schedules/${row.id}`); await load(); ok("Schedule deleted."); });
  }

  async function addTrigger() {
    await act("add-trigger", async () => {
      await post("/api/triggers", {
        project_id: trgProject, branch: trgBranch.trim(), request: trgRequest.trim(),
        mode: trgMode, workflow_id: trgMode === "workflow" ? trgWorkflow : "", check_minutes: Number(trgMinutes),
      });
      await load();
      ok("Git trigger created. It uses the current branch head as the starting point.");
    });
  }

  async function checkTrigger(row: Trigger) {
    await act(`chk-${row.id}`, async () => {
      const result = await post<{ started: boolean; run_id?: string; sha?: string; note?: string; error?: string }>(`/api/triggers/${row.id}/check`);
      await load();
      if (result.error) fail(result.error);
      else ok(result.started ? `New commit ${String(result.sha || "").slice(0, 8)}: started run ${String(result.run_id || "").slice(0, 8)}.` : `No new commit on the branch (${String(result.sha || "").slice(0, 8)}).`);
    });
  }

  async function deleteTrigger(row: Trigger) {
    await act(`tdel-${row.id}`, async () => { await del(`/api/triggers/${row.id}`); await load(); ok("Trigger deleted."); });
  }

  async function addWebhook() {
    await act("add-hook", async () => {
      await post("/api/webhooks", { url: hookUrl.trim(), events: hookEvents.trim() || "*" });
      setHookUrl(""); setHookEvents("*");
      await load();
      ok("Webhook saved.");
    });
  }

  async function testWebhook(row: WebhookRow) {
    await act(`test-${row.id}`, async () => {
      const result = await post<{ ok: boolean; status: number; error: string }>(`/api/webhooks/${row.id}/test`);
      if (result.ok) ok(`Test event delivered (HTTP ${result.status}).`);
      else fail(result.error || "Webhook test failed. Is the receiver running?");
    });
  }

  async function deleteWebhook(row: WebhookRow) {
    await act(`hdel-${row.id}`, async () => { await del(`/api/webhooks/${row.id}`); await load(); ok("Webhook deleted."); });
  }

  const projectSelect = (value: string, set: (value: string) => void, label: string) => (
    <Field label={label}>
      <select className="input" value={value} onChange={(e) => set(e.target.value)}>
        <option value="">Pick a project</option>
        {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </Field>
  );

  const modeSelect = (value: string, set: (value: string) => void, workflow: string, setWorkflow: (value: string) => void) => (
    <>
      <Field label="Mode">
        <select className="input" value={value} onChange={(e) => set(e.target.value)}>
          <option value="act">Act (approve commands and merge)</option>
          <option value="autonomous">Autonomous (no approvals)</option>
          <option value="plan">Plan (approve the plan first)</option>
          <option value="workflow">Workflow</option>
        </select>
      </Field>
      {value === "workflow" && (
        <Field label="Workflow">
          <select className="input" value={workflow} onChange={(e) => setWorkflow(e.target.value)}>
            <option value="">Pick a workflow</option>
            {workflows.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
        </Field>
      )}
    </>
  );

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-6xl mx-auto space-y-4">
        <h2 className="font-semibold">Schedules, Git triggers and webhooks</h2>
        {error && <Notice tone="bad">{error}</Notice>}
        {notice && <Notice tone="ok">{notice}</Notice>}

        <Card title="Scheduled runs">
          <p className="text-xs text-muted mb-2">A schedule starts a background run on a fixed interval. A project can have one active run at a time; if one is active, the schedule waits for the next interval.</p>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {projectSelect(schProject, setSchProject, "Project")}
            <Field label="Request"><input className="input" placeholder="Check dependencies and fix small issues" value={schRequest} onChange={(e) => setSchRequest(e.target.value)} /></Field>
            <Field label="Every (minutes)"><input className="input" type="number" min={1} max={10080} value={schInterval} onChange={(e) => setSchInterval(Number(e.target.value))} /></Field>
            <Field label="Daily time (UTC)" hint="HH:MM, for example 09:30. Empty uses the interval.">
              <input className="input mono" placeholder="09:30" value={schAtTime} onChange={(e) => setSchAtTime(e.target.value)} />
            </Field>
            <Field label="Retries when the run fails" hint="0 to 5. A retry starts the same request again.">
              <input className="input" type="number" min={0} max={5} value={schRetries} onChange={(e) => setSchRetries(Number(e.target.value))} />
            </Field>
            {modeSelect(schMode, setSchMode, schWorkflow, setSchWorkflow)}
            <div className="md:col-span-2 lg:col-span-3">
              <Field label="Follow-up request after a successful run" hint="Optional. Starts another run when the scheduled run finishes with status done.">
                <input className="input" placeholder="Update the docs for the last change" value={schThen} onChange={(e) => setSchThen(e.target.value)} />
              </Field>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn btn-sm btn-primary" disabled={busy !== null || !schProject || !schRequest.trim() || (schMode === "workflow" && !schWorkflow)} onClick={addSchedule}>Add schedule</button>
            {schedules.length > 0 && (
              <>
                <button className="btn btn-sm" disabled={busy !== null} onClick={() => setAllSchedules(true)}>Resume all</button>
                <button className="btn btn-sm" disabled={busy !== null} onClick={() => setAllSchedules(false)}>Pause all</button>
                <span className="text-[11px] text-muted">{schedules.filter((row) => row.enabled).length} of {schedules.length} running</span>
              </>
            )}
          </div>
          {schedules.length === 0 && <div className="text-xs text-muted mt-3">No schedules yet.</div>}
          {schedules.map((row) => (
            <div key={row.id} className="border-t border-default mt-3 pt-2 text-xs space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="badge">{projectName(row.project_id)}</span>
                <span className="font-semibold">{row.request.slice(0, 120)}</span>
                <span className={`badge ${row.enabled ? "text-ok" : "text-muted"}`}>{row.enabled ? "enabled" : "disabled"}</span>
                <div className="ml-auto flex flex-wrap gap-1">
                  <button className="btn btn-sm" disabled={busy !== null} onClick={() => runScheduleNow(row)}>Run now</button>
                  <button className="btn btn-sm" disabled={busy !== null} onClick={() => toggleSchedule(row)}>{row.enabled ? "Disable" : "Enable"}</button>
                  <button className="btn btn-sm" disabled={busy !== null} onClick={() => duplicateSchedule(row)}>Duplicate</button>
                  <button className="btn btn-sm btn-bad" disabled={busy !== null} onClick={() => deleteSchedule(row)}>Delete</button>
                </div>
              </div>
              <div className="text-muted">
                {row.at_time ? `daily at ${row.at_time} UTC` : `every ${row.interval_minutes} min`} · mode {row.mode}{row.workflow_id ? ` (${row.workflow_id})` : ""} · next {row.next_run || "—"} · last {row.last_run || "never"}{row.last_status ? ` (${row.last_status})` : ""}
                {(row.max_retries || 0) > 0 ? ` · retries ${row.retry_count || 0} of ${row.max_retries}` : ""}
                {row.then_request ? ` · follow-up: ${row.then_request.slice(0, 60)}` : ""}
              </div>
              {row.last_error && <div className="text-warn">{row.last_error}</div>}
            </div>
          ))}
        </Card>

        <Card title="Git triggers">
          <p className="text-xs text-muted mb-2">
            Polls a local branch every few minutes and starts a run when its head commit changes. Use <span className="mono">{"{sha}"}</span> and <span className="mono">{"{branch}"}</span> in the request text.
            For GitHub or GitLab push events, add a webhook to <span className="mono">{window.location.origin}/api/git/webhook?project_id=&lt;project id&gt;</span>.
            On a server with logins, set the environment variable <span className="mono">DEVCREW_WEBHOOK_TOKEN</span> and send it as the header <span className="mono">X-DevCrew-Token</span>.
          </p>
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
            {projectSelect(trgProject, setTrgProject, "Project")}
            <Field label="Branch"><input className="input mono" value={trgBranch} onChange={(e) => setTrgBranch(e.target.value)} /></Field>
            <Field label="Check every (minutes)"><input className="input" type="number" min={1} max={1440} value={trgMinutes} onChange={(e) => setTrgMinutes(Number(e.target.value))} /></Field>
            <div className="md:col-span-2 lg:col-span-3">
              <Field label="Request"><input className="input" value={trgRequest} onChange={(e) => setTrgRequest(e.target.value)} /></Field>
            </div>
            {modeSelect(trgMode, setTrgMode, trgWorkflow, setTrgWorkflow)}
          </div>
          <button className="btn btn-sm btn-primary" disabled={busy !== null || !trgProject || !trgBranch.trim() || !trgRequest.trim() || (trgMode === "workflow" && !trgWorkflow)} onClick={addTrigger}>Add trigger</button>
          {triggers.length === 0 && <div className="text-xs text-muted mt-3">No Git triggers yet.</div>}
          {triggers.map((row) => (
            <div key={row.id} className="border-t border-default mt-3 pt-2 text-xs space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="badge">{projectName(row.project_id)}</span>
                <span className="mono">{row.branch}</span>
                <span className="font-semibold">{row.request.slice(0, 120)}</span>
                <div className="ml-auto flex gap-1">
                  <button className="btn btn-sm" disabled={busy !== null} onClick={() => checkTrigger(row)}>Check now</button>
                  <button className="btn btn-sm btn-bad" disabled={busy !== null} onClick={() => deleteTrigger(row)}>Delete</button>
                </div>
              </div>
              <div className="text-muted">
                mode {row.mode} · every {row.check_minutes} min · head {row.last_sha ? row.last_sha.slice(0, 8) : "unknown"} · last check {row.last_check || "never"}
              </div>
              {row.last_error && <div className="text-warn">{row.last_error}</div>}
            </div>
          ))}
        </Card>

        <Card title="Webhooks">
          <p className="text-xs text-muted mb-2">DevCrew sends a JSON POST to these URLs on run status changes and approval requests. Events: <span className="mono">*</span>, <span className="mono">run.status</span>, <span className="mono">approval.request</span>, or a comma-separated list.</p>
          <div className="grid gap-3 md:grid-cols-[2fr_1fr_auto] items-end">
            <Field label="URL"><input className="input mono" placeholder="https://example.com/hook" value={hookUrl} onChange={(e) => setHookUrl(e.target.value)} /></Field>
            <Field label="Events"><input className="input mono" value={hookEvents} onChange={(e) => setHookEvents(e.target.value)} /></Field>
            <button className="btn btn-sm btn-primary mb-3" disabled={busy !== null || !hookUrl.trim()} onClick={addWebhook}>Add webhook</button>
          </div>
          {webhooks.length === 0 && <div className="text-xs text-muted">No webhooks yet.</div>}
          {webhooks.map((row) => (
            <div key={row.id} className="border-t border-default pt-2 mt-2 flex flex-wrap items-center gap-2 text-xs">
              <span className="mono break-all">{row.url}</span>
              <span className="badge">{row.events}</span>
              <div className="ml-auto flex gap-1">
                <button className="btn btn-sm" disabled={busy !== null} onClick={() => testWebhook(row)}>Test</button>
                <button className="btn btn-sm btn-bad" disabled={busy !== null} onClick={() => deleteWebhook(row)}>Delete</button>
              </div>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
