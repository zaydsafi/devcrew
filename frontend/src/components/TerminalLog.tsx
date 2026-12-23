import { useEffect, useRef } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import type { LogLine } from "../App";

const COLORS: Record<string, string> = {
  error: "\x1b[31m",
  warn: "\x1b[33m",
  info: "\x1b[0m",
};

export default function TerminalLog({ lines }: { lines: LogLine[] }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const lastId = useRef(0);

  useEffect(() => {
    if (!boxRef.current) return;
    const terminal = new Terminal({
      convertEol: true,
      fontSize: 11,
      fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
      cursorBlink: false,
      disableStdin: true,
      theme: { background: "#0b1016", foreground: "#cbd5e1" },
    });
    const fit = new FitAddon();
    terminal.loadAddon(fit);
    terminal.open(boxRef.current);
    termRef.current = terminal;
    fitRef.current = fit;
    lastId.current = 0;
    try {
      fit.fit();
    } catch {
      /* the panel can be hidden */
    }
    const onResize = () => {
      try {
        fitRef.current?.fit();
      } catch {
        /* ignore */
      }
    };
    window.addEventListener("resize", onResize);
    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(onResize);
      observer.observe(boxRef.current);
    }
    return () => {
      window.removeEventListener("resize", onResize);
      observer?.disconnect();
      terminal.dispose();
      termRef.current = null;
      fitRef.current = null;
    };
  }, []);

  useEffect(() => {
    const terminal = termRef.current;
    if (!terminal) return;
    const fresh = lines.filter((line) => line.id > lastId.current);
    for (const line of fresh) {
      const color = COLORS[line.level] || COLORS.info;
      terminal.writeln(`\x1b[90m${line.time}\x1b[0m ${color}${line.text}\x1b[0m`);
      lastId.current = line.id;
    }
    if (fresh.length > 0) terminal.scrollToBottom();
  }, [lines]);

  return <div ref={boxRef} className="h-full w-full" aria-label="Live terminal log" />;
}
