import { useEffect, useState } from "react";
import { get, put } from "../api";
import { Card, Field, Notice } from "./ui";

type LocalInfo = {
  running: boolean;
  base_url: string;
  models: { id: string; free: boolean }[];
  offline: boolean;
  preferred_model: string;
  default_model: string;
  error: string;
};

/** Local AI card: run DevCrew with a model on this machine, with no internet. */
export default function LocalAI({ onChanged }: { onChanged?: () => void }) {
  const [info, setInfo] = useState<LocalInfo | null>(null);
  const [url, setUrl] = useState("http://127.0.0.1:11434");
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);

  async function load() {
    try {
      const next = await get<LocalInfo>("/api/me/local");
      setInfo(next);
      setUrl(next.base_url || "http://127.0.0.1:11434");
      setModel(next.preferred_model || next.models[0]?.id || next.default_model);
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function save(patch: { base_url?: string; model?: string; offline?: boolean }, label: string) {
    setBusy(label);
    setMessage(null);
    try {
      await put("/api/me/local", patch);
      await load();
      setMessage({ tone: "ok", text: label });
      onChanged?.();
    } catch (err) {
      setMessage({ tone: "bad", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy("");
    }
  }

  return (
    <Card title="Local AI (runs offline)">
      <div className="text-xs text-muted">
        Use a model on this computer. No internet and no paid key are needed. Install Ollama from ollama.com,
        then run <span className="mono">ollama pull llama3.2</span> once.
      </div>

      {info && (
        <div className={`mt-2 text-xs ${info.running ? "text-good" : "text-muted"}`}>
          {info.running
            ? `Ollama is running. ${info.models.length} local model(s) found.`
            : "Ollama was not found on this address."}
        </div>
      )}
      {info?.error && <div className="text-[11px] text-muted mt-1 mono break-all">{info.error.slice(0, 240)}</div>}

      <div className="grid gap-2 sm:grid-cols-2 mt-3">
        <Field label="Local model address" hint="Ollama uses port 11434. LM Studio and llama.cpp set their own port.">
          <div className="flex gap-2">
            <input className="input mono text-xs" value={url} onChange={(e) => setUrl(e.target.value)} />
            <button className="btn btn-sm shrink-0" disabled={busy === "url"} onClick={() => save({ base_url: url }, "Local address saved.")}>
              Save
            </button>
          </div>
        </Field>

        <Field label="Model for every agent" hint="This account uses the model for all runs and chat.">
          <div className="flex gap-2">
            <select className="input text-xs" value={model} onChange={(e) => setModel(e.target.value)} aria-label="Local model">
              {info?.models.length ? (
                info.models.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.id}
                  </option>
                ))
              ) : (
                <option value={info?.default_model || ""}>{info?.default_model || "No model found"}</option>
              )}
            </select>
            <button className="btn btn-sm shrink-0" disabled={!model || busy === "model"} onClick={() => save({ model }, "Local model saved for this account.")}>
              Use
            </button>
            <button className="btn btn-sm shrink-0" disabled={busy === "refresh"} onClick={load} title="Search again">
              Refresh
            </button>
          </div>
        </Field>
      </div>

      <label className="flex items-center gap-2 text-xs mt-3">
        <input
          type="checkbox"
          checked={Boolean(info?.offline)}
          disabled={busy === "offline"}
          onChange={(e) => save({ offline: e.target.checked }, e.target.checked ? "Offline mode is on. Cloud models are blocked." : "Offline mode is off.")}
        />
        <span>Offline mode: use local models only and block cloud model calls</span>
      </label>

      {info?.offline && (
        <div className="text-[11px] text-muted mt-1">
          Every run of this account uses <span className="mono">{info.preferred_model || info.default_model}</span>.
        </div>
      )}

      {message && (
        <div className="mt-2">
          <Notice tone={message.tone}>{message.text}</Notice>
        </div>
      )}
    </Card>
  );
}
