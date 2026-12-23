import { useState } from "react";

function copy(text: string) {
  try {
    navigator.clipboard?.writeText(text);
  } catch {
    // ignore
  }
}

type Block =
  | { type: "code"; lang: string; text: string }
  | { type: "text"; text: string };

function splitBlocks(input: string): Block[] {
  const blocks: Block[] = [];
  const lines = input.split("\n");
  let i = 0;
  let textBuf: string[] = [];
  while (i < lines.length) {
    const fence = lines[i].match(/^```(\w*)\s*$/);
    if (fence) {
      if (textBuf.length) {
        blocks.push({ type: "text", text: textBuf.join("\n") });
        textBuf = [];
      }
      const lang = fence[1] || "";
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !/^```\s*$/.test(lines[i])) {
        codeLines.push(lines[i]);
        i++;
      }
      blocks.push({ type: "code", lang, text: codeLines.join("\n") });
      i++; // skip closing fence
    } else {
      textBuf.push(lines[i]);
      i++;
    }
  }
  if (textBuf.length) blocks.push({ type: "text", text: textBuf.join("\n") });
  return blocks;
}

function renderInline(text: string): (string | JSX.Element)[] {
  const parts: (string | JSX.Element)[] = [];
  // links, bold, italic, inline code
  const regex = /(\[[^\]]+\]\([^)]+\)|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g;
  let last = 0;
  let match: RegExpExecArray | null;
  let key = 0;
  while ((match = regex.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    const m = match[0];
    if (m.startsWith("`") && m.endsWith("`")) {
      parts.push(<code key={key++} className="mono text-[11px] px-1 py-0.5 rounded bg-[var(--panel-2)] border border-default">{m.slice(1, -1)}</code>);
    } else if (m.startsWith("**") && m.endsWith("**")) {
      parts.push(<strong key={key++}>{m.slice(2, -2)}</strong>);
    } else if (m.startsWith("*") && m.endsWith("*")) {
      parts.push(<em key={key++}>{m.slice(1, -1)}</em>);
    } else {
      const linkMatch = m.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      if (linkMatch) {
        parts.push(
          <a key={key++} href={linkMatch[2]} target="_blank" rel="noreferrer" className="text-[var(--accent)] underline">
            {linkMatch[1]}
          </a>
        );
      } else {
        parts.push(m);
      }
    }
    last = match.index + m.length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return parts;
}

function CodeBlock({ lang, text }: { lang: string; text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="my-2 rounded-lg border border-default overflow-hidden">
      <div className="flex items-center justify-between px-2 py-1 bg-[var(--panel-2)] text-[10px]">
        <span className="text-muted mono">{lang || "code"}</span>
        <button
          className="btn btn-sm"
          onClick={() => {
            copy(text);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="mono text-[11px] p-2 overflow-x-auto whitespace-pre">{text}</pre>
    </div>
  );
}

function TextBlock({ text }: { text: string }) {
  const lines = text.split("\n");
  const out: JSX.Element[] = [];
  let listItems: string[] = [];
  const flushList = () => {
    if (listItems.length) {
      out.push(
        <ul key={out.length} className="list-disc pl-5 space-y-0.5 my-1">
          {listItems.map((li, idx) => (
            <li key={idx}>{renderInline(li)}</li>
          ))}
        </ul>
      );
      listItems = [];
    }
  };
  for (const line of lines) {
    if (/^\s*[-*]\s+/.test(line)) {
      listItems.push(line.replace(/^\s*[-*]\s+/, ""));
      continue;
    }
    flushList();
    if (/^#{1,3}\s/.test(line)) {
      const level = line.match(/^#+/)![0].length;
      const content = line.replace(/^#+\s*/, "");
      const cls = level === 1 ? "text-base font-bold mt-2" : level === 2 ? "text-sm font-semibold mt-2" : "text-xs font-semibold mt-1";
      out.push(<div key={out.length} className={cls}>{renderInline(content)}</div>);
    } else if (line.trim() === "") {
      out.push(<div key={out.length} className="h-1" />);
    } else {
      out.push(<p key={out.length} className="my-0.5 leading-relaxed">{renderInline(line)}</p>);
    }
  }
  flushList();
  return <div className="text-sm whitespace-normal">{out}</div>;
}

export default function Markdown({ content }: { content: string }) {
  const blocks = splitBlocks(content);
  return (
    <div>
      {blocks.map((block, idx) =>
        block.type === "code" ? (
          <CodeBlock key={idx} lang={block.lang} text={block.text} />
        ) : (
          <TextBlock key={idx} text={block.text} />
        )
      )}
    </div>
  );
}
