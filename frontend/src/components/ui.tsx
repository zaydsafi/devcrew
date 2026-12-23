import { useEffect, useState, type ReactNode } from "react";

function stored(key: string, fallback: boolean): boolean {
  try {
    const value = window.localStorage.getItem(key);
    return value === null ? fallback : value !== "closed";
  } catch {
    return fallback;
  }
}

export function Card({
  title,
  children,
  right,
  className = "",
  id,
  collapsible = true,
  defaultOpen = true,
}: {
  title?: string;
  children: ReactNode;
  right?: ReactNode;
  className?: string;
  id?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
}) {
  const key = `devcrew.section.${id || title || "card"}`;
  const [open, setOpen] = useState(() => stored(key, defaultOpen));

  useEffect(() => {
    try {
      window.localStorage.setItem(key, open ? "open" : "closed");
    } catch {
      // Private mode and full storage: the section just stays open.
    }
  }, [key, open]);

  const canHide = collapsible && Boolean(title);
  return (
    <section className={`card p-4 min-w-0 ${className}`} data-section={id || title || undefined}>
      {(title || right) && (
        <div className="flex items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2 min-w-0">
            {canHide && (
              <button
                type="button"
                className="fb-section-toggle"
                onClick={() => setOpen((value) => !value)}
                aria-expanded={open}
                aria-label={`${open ? "Hide" : "Show"} ${title}`}
                title={`${open ? "Hide" : "Show"} this section`}
              >
                {open ? "Hide" : "Show"}
              </button>
            )}
            {title && <h3 className="font-semibold text-sm truncate">{title}</h3>}
          </div>
          {right}
        </div>
      )}
      {open ? children : null}
      {!open && <div className="text-xs text-muted">This section is hidden. Press Show to open it.</div>}
    </section>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block mb-3">
      <div className="text-xs font-semibold mb-1">{label}</div>
      {children}
      {hint && <div className="text-xs text-muted mt-1">{hint}</div>}
    </label>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "bad" | "ok"; children: ReactNode }) {
  const color = tone === "bad" ? "text-bad" : tone === "warn" ? "text-warn" : tone === "ok" ? "text-ok" : "text-muted";
  return <div className={`panel-2 border border-default rounded-lg px-3 py-2 text-xs ${color}`}>{children}</div>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="h-full flex flex-col items-center justify-center text-center p-6 gap-2">
      <div className="font-semibold">{title}</div>
      {children && <div className="text-xs text-muted max-w-md">{children}</div>}
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-xs text-muted">
      <span className="inline-block w-3 h-3 rounded-full border-2 border-current border-t-transparent animate-spin" />
      {label}
    </span>
  );
}
