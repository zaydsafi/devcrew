import { useEffect, useState } from "react";
import { del, get, post, put } from "../api";
import type { DeviceRow, MyProvider, StorageInfo } from "../types";
import { Card, Field, Notice } from "./ui";

type Props = { onChanged?: () => void };

function sizeText(value: number): string {
  if (!value) return "0 B";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

/** Private account space: own model keys, storage use and devices. Every account sees this. */
export default function MyAccount({ onChanged }: Props) {
  const [providers, setProviders] = useState<MyProvider[]>([]);
  const [prefs, setPrefs] = useState({ provider: "", model: "" });
  const [folder, setFolder] = useState("");
  const [selected, setSelected] = useState("");
  const [key, setKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [storage, setStorage] = useState<StorageInfo | null>(null);
  const [devices, setDevices] = useState<DeviceRow[]>([]);
  const [deviceName, setDeviceName] = useState("");
  const [deviceKind, setDeviceKind] = useState("phone");
  const [freshToken, setFreshToken] = useState<{ name: string; token: string } | null>(null);
  const [message, setMessage] = useState<{ tone: "ok" | "bad" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState("");

  async function load() {
    try {
      const [p, s, d] = await Promise.all([
        get<{ providers: MyProvider[]; preferences: { provider: string; model: string }; folder: string }>("/api/me/providers"),
        get<StorageInfo>("/api/me/storage"),
        get<DeviceRow[]>("/api/me/devices"),
      ]);
      setProviders(p.providers);
      setPrefs(p.preferences || { provider: "", model: "" });
      setFolder(p.folder);
      setStorage(s);
      setDevices(d);
      setSelected((prev) => prev || p.providers.find((item) => item.has_key)?.name || p.providers[0]?.name || "");
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  useEffect(() => { load(); }, []);

  const current = providers.find((item) => item.name === selected);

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

  async function saveKey() {
    if (!current || !key.trim()) return;
    await run("key", async () => {
      await put(`/api/me/providers/${current.name}/key`, { key: key.trim(), base_url: baseUrl || current.base_url });
      setKey("");
      await load();
      setMessage({ tone: "ok", text: `Your own key is saved for ${current.label}. It stays in your private folder ${folder}/providers.json.` });
      onChanged?.();
    });
  }

  async function testKey() {
    if (!current) return;
    await run("test", async () => {
      const result = await post<{ detail: string }>(`/api/me/providers/${current.name}/test`, { base_url: baseUrl || current.base_url });
      setMessage({ tone: "ok", text: result.detail });
    });
  }

  async function removeKey() {
    if (!current) return;
    await run("remove", async () => {
      await del(`/api/me/providers/${current.name}/key`);
      await load();
      setMessage({ tone: "ok", text: `Your key for ${current.label} is removed.` });
    });
  }

  async function savePrefs() {
    await run("prefs", async () => {
      const saved = await put<{ provider: string; model: string }>("/api/me/preferences", prefs);
      setPrefs(saved);
      setMessage({ tone: "ok", text: "Your provider choice is saved for your account only." });
      onChanged?.();
    });
  }

  async function cleanup() {
    await run("clean", async () => {
      const result = await post<{ freed_bytes: number }>("/api/me/storage/cleanup");
      await load();
      setMessage({ tone: "ok", text: `Cleanup freed ${sizeText(result.freed_bytes)}.` });
    });
  }

  async function addDevice() {
    if (!deviceName.trim()) return;
    await run("device", async () => {
      const row = await post<DeviceRow & { token: string }>("/api/me/devices", { name: deviceName.trim(), kind: deviceKind });
      setFreshToken({ name: row.name, token: row.token });
      setDeviceName("");
      await load();
    });
  }

  async function toggleDevice(row: DeviceRow) {
    await run(`dev-${row.id}`, async () => {
      await put(`/api/me/devices/${row.id}`, { allowed: !row.allowed });
      await load();
      setMessage({
        tone: "info",
        text: row.allowed ? `Agents can no longer use ${row.name}.` : `Agents may now use ${row.name}. You can turn this off at any time.`,
      });
    });
  }

  async function testDevice(row: DeviceRow) {
    await run(`cmd-${row.id}`, async () => {
      await post(`/api/me/devices/${row.id}/command`, { action: "show_message", args: { text: "Hello from DevCrew" } });
      setMessage({ tone: "ok", text: `A test command is queued for ${row.name}. The device gets it on its next poll.` });
    });
  }

  async function removeDevice(row: DeviceRow) {
    await run(`del-${row.id}`, async () => {
      await del(`/api/me/devices/${row.id}`);
      await load();
    });
  }

  const pct = storage?.percent ?? null;

  return (
    <>
      {message && <Notice tone={message.tone}>{message.text}</Notice>}

      <Card title="My model keys" right={<span className="badge">private to you</span>}>
        <p className="text-xs text-muted mb-2">
          Your own provider keys work only for your account. They are saved in your private folder
          <span className="mono"> {folder || "users/…"}/providers.json</span> (mode 0600) and never in the database.
          Agents use your key first, then the owner key.
        </p>
        <div className="flex flex-wrap gap-1 mb-3">
          {providers.map((item) => (
            <button
              key={item.name}
              className={`btn btn-sm ${selected === item.name ? "btn-primary" : ""}`}
              onClick={() => { setSelected(item.name); setBaseUrl(item.base_url); setKey(""); }}
            >
              {item.label}{item.has_key ? " ✓" : ""}
            </button>
          ))}
        </div>
        {current && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-start gap-2">
              <input
                className="input mono flex-1 min-w-[220px]"
                type="password"
                autoComplete="off"
                placeholder={current.has_key ? `Your key is saved (${current.key_hint}). Paste a new key to replace it.` : "Paste your own API key"}
                value={key}
                onChange={(event) => setKey(event.target.value)}
              />
              <button className="btn btn-primary" disabled={!key.trim() || busy !== ""} onClick={saveKey}>{busy === "key" ? "Saving…" : "Save my key"}</button>
              <button className="btn" disabled={busy !== "" || !current.has_key} onClick={testKey}>{busy === "test" ? "Testing…" : "Test"}</button>
              {current.has_key && <button className="btn btn-bad" disabled={busy !== ""} onClick={removeKey}>Remove</button>}
            </div>
            {current.name === "custom" && (
              <input className="input mono" placeholder="Base URL, e.g. http://localhost:8080/v1" value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} />
            )}
            {current.key_url && (
              <div className="text-xs text-muted">Get a key: <a className="underline" href={current.key_url} target="_blank" rel="noreferrer">{current.key_url}</a></div>
            )}
          </div>
        )}
        <div className="grid gap-3 md:grid-cols-3 mt-3 border-t border-default pt-3">
          <Field label="My default provider" hint="Used for your chat and runs. Empty uses the owner default.">
            <select className="input" value={prefs.provider} onChange={(event) => setPrefs({ ...prefs, provider: event.target.value })}>
              <option value="">Owner default</option>
              {providers.map((item) => <option key={item.name} value={item.name}>{item.label}</option>)}
            </select>
          </Field>
          <Field label="My default model" hint="For example openai/gpt-4o-mini. Empty uses the default.">
            <input className="input mono" value={prefs.model} onChange={(event) => setPrefs({ ...prefs, model: event.target.value })} />
          </Field>
          <div className="flex items-end pb-2">
            <button className="btn btn-sm btn-primary" disabled={busy !== ""} onClick={savePrefs}>Save my choice</button>
          </div>
        </div>
      </Card>

      <Card title="My storage" right={storage ? <span className="badge">{storage.plan} plan</span> : undefined}>
        {!storage && <div className="text-xs text-muted">Reading storage…</div>}
        {storage && (
          <>
            <div className="flex flex-wrap items-baseline gap-2 mb-1">
              <span className="text-lg font-bold">{sizeText(storage.total_bytes)}</span>
              <span className="text-xs text-muted">
                {storage.limit_mb ? `of ${storage.limit_mb.toLocaleString()} MB on the ${storage.plan} plan` : "no limit on this plan"}
              </span>
              {pct !== null && <span className={`badge ${pct >= 90 ? "text-bad" : pct >= 80 ? "text-warn" : "text-ok"}`}>{pct}%</span>}
            </div>
            {pct !== null && (
              <div className="h-2 rounded-full bg-[var(--panel-2)] overflow-hidden mb-3">
                <div className={`h-full ${pct >= 90 ? "bg-red-500" : pct >= 80 ? "bg-amber-500" : "bg-emerald-500"}`} style={{ width: `${Math.min(100, pct)}%` }} />
              </div>
            )}
            <div className="grid gap-2 grid-cols-2 sm:grid-cols-4 text-xs mb-3">
              <div className="panel-2 border border-default rounded-lg p-2"><div className="text-[10px] uppercase text-muted">Project files</div><b>{sizeText(storage.project_bytes)}</b></div>
              <div className="panel-2 border border-default rounded-lg p-2"><div className="text-[10px] uppercase text-muted">Account folders</div><b>{sizeText(storage.user_bytes)}</b></div>
              <div className="panel-2 border border-default rounded-lg p-2"><div className="text-[10px] uppercase text-muted">Team files</div><b>{sizeText(storage.team_bytes)}</b></div>
              <div className="panel-2 border border-default rounded-lg p-2"><div className="text-[10px] uppercase text-muted">My folder</div><b>{sizeText(storage.private_folder_bytes)}</b></div>
            </div>
            {storage.projects.length > 0 && (
              <div className="text-xs space-y-1 mb-2">
                <div className="font-semibold">Largest projects</div>
                {storage.projects.slice(0, 5).map((row) => (
                  <div key={row.id} className="flex justify-between gap-2 border-t border-default py-1">
                    <span className="truncate">{row.name}</span>
                    <span className="text-muted shrink-0">{sizeText(row.bytes)}</span>
                  </div>
                ))}
              </div>
            )}
            <p className="text-xs text-muted mb-2">A new project is blocked when the team is over its plan limit. Archive or delete projects to free space.</p>
            <button className="btn btn-sm" disabled={busy !== ""} onClick={cleanup}>{busy === "clean" ? "Cleaning…" : "Clean my temp files"}</button>
          </>
        )}
      </Card>

      <Card title="My devices" right={<span className="badge">{devices.filter((row) => row.allowed).length} allowed</span>}>
        <p className="text-xs text-muted mb-2">
          Add your phone or computer. Turn permission on when you want an agent to use that device. With permission off,
          every command is refused. A device reads commands at <span className="mono">POST /api/devices/poll</span> with its
          token, then reports back at <span className="mono">POST /api/devices/result</span>. The app has no built-in phone app yet.
        </p>
        <div className="flex flex-wrap items-end gap-2 mb-2">
          <Field label="Device name"><input className="input" placeholder="My phone" value={deviceName} onChange={(event) => setDeviceName(event.target.value)} /></Field>
          <Field label="Kind">
            <select className="input" value={deviceKind} onChange={(event) => setDeviceKind(event.target.value)}>
              <option value="phone">Phone</option>
              <option value="computer">Computer</option>
            </select>
          </Field>
          <button className="btn btn-sm btn-primary mb-3" disabled={!deviceName.trim() || busy !== ""} onClick={addDevice}>Add device</button>
        </div>
        {freshToken && (
          <Notice tone="info">
            Token for {freshToken.name} (shown once): <span className="mono break-all">{freshToken.token}</span>
          </Notice>
        )}
        {devices.length === 0 && <div className="text-xs text-muted mt-2">No devices yet.</div>}
        {devices.map((row) => (
          <div key={row.id} className="border-t border-default mt-2 pt-2 text-xs space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="badge">{row.kind}</span>
              <span className="font-semibold">{row.name}</span>
              <span className={`badge ${row.allowed ? "text-ok" : "text-muted"}`}>{row.allowed ? "agent may use" : "permission off"}</span>
              <div className="ml-auto flex flex-wrap gap-1">
                <button className="btn btn-sm" disabled={busy !== ""} onClick={() => toggleDevice(row)}>{row.allowed ? "Turn off" : "Allow agents"}</button>
                <button className="btn btn-sm" disabled={busy !== "" || !row.allowed} onClick={() => testDevice(row)}>Send test</button>
                <button className="btn btn-sm btn-bad" disabled={busy !== ""} onClick={() => removeDevice(row)}>Remove</button>
              </div>
            </div>
            <div className="text-muted">last seen {row.last_seen || "never"}</div>
          </div>
        ))}
      </Card>
    </>
  );
}
