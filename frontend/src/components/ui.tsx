import type { ReactNode } from "react";

export function Card({ title, children, right, className = "" }: { title?: string; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`card p-4 min-w-0 ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between mb-3">
          {title && <h3 className="font-semibold text-sm">{title}</h3>}
          {right}
        </div>
      )}
      {children}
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
