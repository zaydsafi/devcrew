import { useEffect, useMemo, useRef, useState } from "react";
import { IconByName } from "./Icons";

export type CommandItem = {
  id: string;
  label: string;
  group: string;
  icon?: string;
  hint?: string;
  run: () => void | Promise<void>;
};

type Props = {
  open: boolean;
  items: CommandItem[];
  onClose: () => void;
};

export default function CommandPalette({ open, items, onClose }: Props) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter((item) =>
      `${item.label} ${item.group} ${item.hint || ""}`.toLowerCase().includes(q),
    );
  }, [items, query]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActive(0);
      window.setTimeout(() => inputRef.current?.focus(), 0);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.key === "ArrowDown") {
        event.preventDefault();
        setActive((index) => Math.min(index + 1, Math.max(0, filtered.length - 1)));
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActive((index) => Math.max(0, index - 1));
      } else if (event.key === "Enter") {
        event.preventDefault();
        const item = filtered[active];
        if (item) {
          onClose();
          void item.run();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, filtered, active, onClose]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  useEffect(() => {
    if (!open) return;
    const node = listRef.current?.querySelector(`[data-index="${active}"]`);
    node?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  if (!open) return null;

  let lastGroup = "";
  return (
    <div
      className="fixed inset-0 z-50 fb-command-backdrop flex items-start justify-center pt-[12vh] px-3"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
    >
      <div className="fb-command-panel w-full max-w-lg animate-in">
        <div className="flex items-center gap-2 border-b border-default px-3">
          <IconByName name="search" size={16} />
          <input
            ref={inputRef}
            className="fb-command-input"
            placeholder="Search actions, tabs and projects…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label="Search commands"
          />
          <span className="fb-kbd">Esc</span>
        </div>
        <div ref={listRef} className="max-h-80 overflow-auto py-1">
          {filtered.length === 0 && (
            <div className="px-4 py-6 text-xs text-muted text-center">No matching commands.</div>
          )}
          {filtered.map((item, index) => {
            const showGroup = item.group !== lastGroup;
            lastGroup = item.group;
            return (
              <div key={item.id}>
                {showGroup && <div className="fb-section-label pt-2 pb-1">{item.group}</div>}
                <button
                  type="button"
                  data-index={index}
                  data-active={index === active}
                  className="fb-command-item"
                  onMouseEnter={() => setActive(index)}
                  onClick={() => {
                    onClose();
                    void item.run();
                  }}
                >
                  <span className="text-muted">
                    <IconByName name={item.icon || "sparkles"} size={14} />
                  </span>
                  <span className="flex-1 truncate">{item.label}</span>
                  {item.hint && <span className="text-[11px] text-muted mono">{item.hint}</span>}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
