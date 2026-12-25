import { useEffect, useState } from "react";
import { del, get, post, put } from "../api";
import type { IntegrationApp } from "../types";
import { Card, Field, Notice } from "./ui";

/** Popular app integrations. Every account connects its own apps. */
export default function Integrations() {
  const [apps, setApps] = useState<IntegrationApp[]>([]);
  const [draft, setDraft] = useState<Record<string, Record<string, string>>>({});
  const [message, setMessage] = useState<{ tone: "ok" | "bad" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [chatText, setChatText] = useState<Record<string, string>>({});
  const [issue, setIssue] = useState({ title: "", body: "" });
  const [noteText, setNoteText] = useState("");

  async function load() {
    try {
      const data = await get<{ apps: IntegrationApp[] }>("/api/integrations");
      setApps(data.apps);
      setDraft((prev) => {
        const next: Record<string, Record<string, string>> = { ...prev };
        for (const app of data.apps) {
          next[app.name] = next[app.name] || {};
          for (const field of app.fields) {
            if (!field.secret) next[app.name][field.key] = next[app.name][field.key] || field.value || "";
          }
        }
        return next;
      });
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  useEffect(() => { load(); }, []);

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    try {
      await fn();
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy("");
    }
  }

  async function save(app: IntegrationApp) {
    await run(`save-${app.name}`, async () => {
      await put(`/api/integrations/${app.name}`, draft[app.name] || {});
      await load();
      setMessage({ tone: "ok", text: `${app.label} is connected for your account.` });
    });
  }

  async function test(app: IntegrationApp) {
    await run(`test-${app.name}`, async () => {
      const result = await post<{ ok: boolean; detail: string }>(`/api/integrations/${app.name}/test`);
      setMessage({ tone: result.ok ? "ok" : "bad", text: result.detail });
    });
  }

  async function remove(app: IntegrationApp) {
    await run(`del-${app.name}`, async () => {
      await del(`/api/integrations/${app.name}`);
      await load();
      setMessage({ tone: "ok", text: `${app.label} is disconnected.` });
    });
  }

  async function toggleNotify(app: IntegrationApp) {
    await run(`notify-${app.name}`, async () => {
      await put(`/api/integrations/${app.name}`, { notify_runs: !app.notify_runs });
      await load();
    });
  }

  async function send(app: IntegrationApp) {
    const text = (chatText[app.name] || "").trim();
    if (!text) return;
    await run(`send-${app.name}`, async () => {
      const result = await post<{ ok: boolean; status: number; detail: string }>(`/api/integrations/${app.name}/message`, { text });
      setMessage({ tone: result.ok ? "ok" : "bad", text: result.ok ? `Message sent to ${app.label}.` : `HTTP ${result.status}. ${result.detail}` });
      if (result.ok) setChatText((prev) => ({ ...prev, [app.name]: "" }));
    });
  }

  async function openIssue() {
    await run("issue", async () => {
      const result = await post<{ ok: boolean; status: number; detail: string }>("/api/integrations/github/issue", issue);
      setMessage({ tone: result.ok ? "ok" : "bad", text: result.ok ? "Issue created on GitHub." : `HTTP ${result.status}. ${result.detail}` });
      if (result.ok) setIssue({ title: "", body: "" });
    });
  }

  async function addNote() {
    await run("note", async () => {
      const result = await post<{ ok: boolean; status: number; detail: string }>("/api/integrations/notion/note", { text: noteText });
      setMessage({ tone: result.ok ? "ok" : "bad", text: result.ok ? "Note added to Notion." : `HTTP ${result.status}. ${result.detail}` });
      if (result.ok) setNoteText("");
    });
  }

  return (
    <Card title="App integrations" right={<span className="badge">{apps.filter((app) => app.connected).length} connected</span>}>
      <p className="text-xs text-muted mb-3">
        Connect your own apps. They belong to your account only. Chat apps get a message when a run of yours
        finishes, fails or stops. The settings stay in your private folder.
      </p>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}
      <div className="grid gap-3 md:grid-cols-2">
        {apps.map((app) => {
          const values = draft[app.name] || {};
          return (
            <div key={app.name} className="panel-2 border border-default rounded-lg p-2 space-y-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold">{app.label}</span>
                <span className={`badge ${app.connected ? "text-ok" : "text-muted"}`}>{app.connected ? "connected" : "not connected"}</span>
                {app.connected && app.kind === "chat" && (
                  <button className={`btn btn-sm ml-auto ${app.notify_runs ? "btn-primary" : ""}`} disabled={busy !== ""} onClick={() => toggleNotify(app)}>
                    {app.notify_runs ? "Run messages ON" : "Run messages off"}
                  </button>
                )}
              </div>
              <p className="text-[11px] text-muted">{app.help}</p>
              {app.fields.map((field) => (
                <Field key={field.key} label={field.label} hint={field.secret && field.has_value ? "Saved. Leave empty to keep it." : undefined}>
                  <input
                    className="input mono text-xs"
                    type={field.secret ? "password" : "text"}
                    autoComplete="off"
                    placeholder={field.placeholder || (field.has_value ? field.value : "")}
                    value={values[field.key] || ""}
                    onChange={(event) => setDraft((prev) => ({ ...prev, [app.name]: { ...(prev[app.name] || {}), [field.key]: event.target.value } }))}
                  />
                </Field>
              ))}
              <div className="flex flex-wrap gap-1">
                <button className="btn btn-sm btn-primary" disabled={busy !== ""} onClick={() => save(app)}>{busy === `save-${app.name}` ? "Saving…" : app.connected ? "Save" : "Connect"}</button>
                {app.connected && <button className="btn btn-sm" disabled={busy !== ""} onClick={() => test(app)}>{busy === `test-${app.name}` ? "Testing…" : "Test"}</button>}
                {app.connected && <button className="btn btn-sm btn-bad" disabled={busy !== ""} onClick={() => remove(app)}>Remove</button>}
                {app.docs && <a className="btn btn-sm" href={app.docs} target="_blank" rel="noreferrer">Docs</a>}
              </div>
              {app.connected && app.kind === "chat" && (
                <div className="flex gap-1">
                  <input
                    className="input text-xs"
                    placeholder={`Send a message to ${app.label}`}
                    value={chatText[app.name] || ""}
                    onChange={(event) => setChatText((prev) => ({ ...prev, [app.name]: event.target.value }))}
                    onKeyDown={(event) => { if (event.key === "Enter") send(app); }}
                  />
                  <button className="btn btn-sm" disabled={busy !== "" || !(chatText[app.name] || "").trim()} onClick={() => send(app)}>Send</button>
                </div>
              )}
              {app.name === "github" && app.connected && (
                <div className="space-y-1">
                  <input className="input text-xs" placeholder="Issue title" value={issue.title} onChange={(event) => setIssue({ ...issue, title: event.target.value })} />
                  <textarea className="input text-xs resize-y" rows={2} placeholder="Issue body" value={issue.body} onChange={(event) => setIssue({ ...issue, body: event.target.value })} />
                  <button className="btn btn-sm" disabled={busy !== "" || !issue.title.trim()} onClick={openIssue}>{busy === "issue" ? "Creating…" : "Create issue"}</button>
                </div>
              )}
              {app.name === "notion" && app.connected && (
                <div className="space-y-1">
                  <textarea className="input text-xs resize-y" rows={2} placeholder="Text to add to the page" value={noteText} onChange={(event) => setNoteText(event.target.value)} />
                  <button className="btn btn-sm" disabled={busy !== "" || !noteText.trim()} onClick={addNote}>{busy === "note" ? "Adding…" : "Append note"}</button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </Card>
  );
}
