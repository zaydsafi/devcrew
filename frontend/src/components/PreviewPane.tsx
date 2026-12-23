import { useState } from "react";
import { IconByName } from "./Icons";

const STORAGE_KEY = "devcrew.preview.url";

export default function PreviewPane() {
  const [url, setUrl] = useState(() => window.localStorage.getItem(STORAGE_KEY) || "");
  const [input, setInput] = useState(url);
  const [reloadKey, setReloadKey] = useState(0);
  const [error, setError] = useState("");

  function normalize(value: string): string {
    const trimmed = value.trim();
    if (!trimmed) return "";
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    return `http://${trimmed}`;
  }

  function load() {
    const next = normalize(input);
    if (!next) {
      setError("Enter a URL to preview.");
      return;
    }
    setError("");
    setUrl(next);
    setInput(next);
    window.localStorage.setItem(STORAGE_KEY, next);
    setReloadKey((key) => key + 1);
  }

  const suggestions = ["http://localhost:5173", "http://localhost:3000", "http://localhost:8080"];

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="flex flex-wrap items-center gap-2 px-3 py-2 border-b border-default shrink-0">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
          <IconByName name="monitor" size={14} />
          Preview
        </span>
        <input
          className="input mono text-xs flex-1 min-w-[200px]"
          placeholder="http://localhost:5173"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") load(); }}
          aria-label="Preview URL"
        />
        <button className="btn btn-sm btn-primary" onClick={load}>
          <IconByName name="globe" size={12} />
          Load
        </button>
        <button className="btn btn-sm btn-icon" title="Reload preview" aria-label="Reload preview" disabled={!url} onClick={() => setReloadKey((key) => key + 1)}>
          <IconByName name="refresh" size={13} />
        </button>
        {url && (
          <a className="btn btn-sm btn-icon" href={url} target="_blank" rel="noreferrer" title="Open in a new tab" aria-label="Open in a new tab">
            <IconByName name="arrowRight" size={13} />
          </a>
        )}
      </div>
      {error && <div className="px-3 py-1 text-xs text-bad">{error}</div>}
      {!url ? (
        <div className="flex-1 flex flex-col items-center justify-center gap-3 p-6 text-center">
          <IconByName name="monitor" size={26} />
          <div className="text-sm font-semibold">Preview your running app</div>
          <div className="text-xs text-muted max-w-md">
            Start your project's dev server, then load its address here. The page shows inside DevCrew.
          </div>
          <div className="flex flex-wrap gap-1 justify-center">
            {suggestions.map((item) => (
              <button key={item} className="btn btn-sm mono" onClick={() => { setInput(item); const next = normalize(item); setUrl(next); window.localStorage.setItem(STORAGE_KEY, next); setReloadKey((k) => k + 1); }}>
                {item.replace(/^http:\/\//, "")}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <iframe
          key={reloadKey}
          title="App preview"
          src={url}
          className="flex-1 min-h-0 w-full bg-white"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
        />
      )}
    </div>
  );
}
