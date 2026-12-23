import { useEffect, useRef, useState } from "react";
import { del, get, post } from "../api";
import type { Project, Run } from "../types";
import { Spinner } from "./ui";
import Markdown from "./Markdown";
import { IconByName } from "./Icons";

type Message = { id: string; role: string; content: string; meta?: string; created_at: string };
type Assignment = { agent_id: string; name: string; title: string };

function assignmentsOf(message: Message): Assignment[] {
  if (!message.meta) return [];
  try {
    const parsed = JSON.parse(message.meta);
    return Array.isArray(parsed?.assignments) ? parsed.assignments : [];
  } catch {
    return [];
  }
}

function AssignedChips({ items }: { items: Assignment[] }) {
  if (!items.length) return null;
  return (
    <div className="fb-chat-assign">
      <span className="text-[10px] text-muted">Assigned to</span>
      {items.map((item) => (
        <span key={item.agent_id} className="fb-pill" title={item.title}>
          <IconByName name="sparkles" size={10} />
          {item.name}
        </span>
      ))}
    </div>
  );
}

type Props = {
  project: Project | null;
  run: Run | null;
  chatStream: string;
  onStartRun: (request: string, mode: string, target?: Project) => Promise<void>;
  onCreateWorkspace: (text: string) => Promise<Project>;
  onRunControl: (action: "pause" | "resume" | "stop" | "undo") => Promise<void>;
  variant?: "compact" | "full";
};

const SUGGESTIONS = [
  { icon: "code", text: "Explain how this project is structured" },
  { icon: "sparkles", text: "Add a health check endpoint with a test" },
  { icon: "alert", text: "Find bugs in the main module and fix them" },
  { icon: "file", text: "Write a README for this project" },
];

export default function ChatPanel({ project, run, chatStream, onStartRun, onCreateWorkspace, onRunControl, variant = "compact" }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [mode, setMode] = useState("act");
  const [busy, setBusy] = useState<"chat" | "run" | null>(null);
  const [error, setError] = useState("");
  const [model, setModel] = useState("");
  const [models, setModels] = useState<{ id: string; label: string }[]>([]);
  const [notice, setNotice] = useState("");
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const full = variant === "full";

  async function load(projectId?: string) {
    const id = projectId || project?.id;
    if (!id) return;
    try {
      setMessages(await get<Message[]>(`/api/projects/${id}/messages`));
    } catch {
      setMessages([]);
    }
  }

  useEffect(() => {
    setError("");
    setNotice("");
    load();
  }, [project?.id]);

  // The model list comes from the providers that have a key, plus the demo model.
  useEffect(() => {
    (async () => {
      const found: { id: string; label: string }[] = [];
      try {
        const settings = await get<{ default_agent_model?: string; demo_mode?: boolean }>("/api/settings");
        if (settings.demo_mode) found.push({ id: "fake/fake", label: "Demo model (offline)" });
        if (settings.default_agent_model) found.unshift({ id: settings.default_agent_model, label: `Default · ${settings.default_agent_model}` });
      } catch { /* the picker stays empty */ }
      try {
        const providers = await get<{ name: string; label: string; has_key: boolean; models?: string[] }[]>("/api/providers");
        for (const provider of providers) {
          if (!provider.has_key) continue;
          for (const id of (provider.models || []).slice(0, 12)) {
            const modelId = id.includes("/") ? id : `${provider.name}/${id}`;
            if (!found.some((item) => item.id === modelId)) found.push({ id: modelId, label: `${provider.label} · ${id}` });
          }
        }
      } catch { /* no provider list: the default model is used */ }
      setModels(found.slice(0, 40));
    })();
  }, []);

  function exportChat() {
    if (!messages.length) {
      setNotice("There is no message to export yet.");
      return;
    }
    const lines = messages.map((message) => `**${message.role === "user" ? "You" : "DevCrew"}** (${message.created_at})\n\n${message.content}`);
    const blob = new Blob([`# DevCrew chat — ${project?.name || "project"}\n\n${lines.join("\n\n---\n\n")}`], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `devcrew-chat-${new Date().toISOString().slice(0, 10)}.md`;
    link.click();
    URL.revokeObjectURL(url);
    setNotice("The chat is saved as a Markdown file.");
  }

  async function clearChat() {
    const id = project?.id;
    if (!id) return;
    if (!window.confirm("Clear the chat of this project? Runs and tasks are kept.")) return;
    try {
      await del(`/api/projects/${id}/messages`);
      setMessages([]);
      setNotice("The chat is cleared.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function regenerate() {
    const lastUser = [...messages].reverse().find((message) => message.role === "user");
    if (!lastUser) {
      setNotice("Ask something first, then you can ask the model again.");
      return;
    }
    setText(lastUser.content);
    window.setTimeout(() => inputRef.current?.focus(), 0);
    setNotice("The last question is in the box. Press Send to ask again.");
  }

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, chatStream, busy]);

  async function sendChat() {
    if (!text.trim() || busy) return;
    setBusy("chat");
    setError("");
    try {
      const target = project ?? (await onCreateWorkspace(text.trim()));
      await post("/api/chat", {
        project_id: target.id,
        message: text.trim(),
        model,
        history: messages.slice(-10).map((m) => ({ role: m.role, content: m.content })),
      });
      setText("");
      await load(target.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function startRun() {
    if (!text.trim() || busy) return;
    setBusy("run");
    setError("");
    try {
      const target = project ?? (await onCreateWorkspace(text.trim()));
      await onStartRun(text.trim(), mode, target);
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      startRun();
    }
    if (full && event.key === "Enter" && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
      event.preventDefault();
      sendChat();
    }
  }

  function useSuggestion(value: string) {
    setText(value);
    window.setTimeout(() => inputRef.current?.focus(), 0);
  }

  const active = run && ["running", "needs_approval", "paused", "stopping"].includes(run.status);

  const runControls = (
    <>
      {active && run && (
        <>
          <span className="fb-pill text-warn">{run.status.replace("_", " ")}</span>
          <div className="ml-auto flex gap-1">
            {run.status === "running" && (
              <button className="btn btn-sm" onClick={() => onRunControl("pause")}>
                <IconByName name="pause" size={12} />
                Pause
              </button>
            )}
            {(run.status === "paused" || run.status === "needs_approval") && (
              <button className="btn btn-sm" onClick={() => onRunControl("resume")}>
                <IconByName name="play" size={12} />
                Resume
              </button>
            )}
            <button className="btn btn-sm btn-bad" onClick={() => onRunControl("stop")}>
              <IconByName name="stop" size={12} />
              Stop
            </button>
          </div>
        </>
      )}
      {run && !active && run.status === "done" && (
        <button className="btn btn-sm ml-auto" onClick={() => onRunControl("undo")} title="Reset the project to the checkpoint before this run">
          <IconByName name="refresh" size={12} />
          Undo run
        </button>
      )}
    </>
  );

  const chatTools = (
    <div className="flex flex-wrap items-center gap-1.5 px-3 py-1.5 border-b border-default shrink-0 text-xs">
      <select
        className="input !w-auto !py-1 text-xs max-w-[240px]"
        value={model}
        onChange={(event) => setModel(event.target.value)}
        aria-label="Model for this chat"
        title="Pick the model that answers this chat. Empty uses the default model."
      >
        <option value="">Default model</option>
        {models.map((item) => (
          <option key={item.id} value={item.id}>{item.label}</option>
        ))}
      </select>
      <button className="btn btn-sm" onClick={regenerate} title="Put the last question back in the box">
        <IconByName name="refresh" size={11} /> Regenerate
      </button>
      <button className="btn btn-sm" onClick={exportChat} title="Save the chat as a Markdown file">
        <IconByName name="download" size={11} /> Export
      </button>
      <button className="btn btn-sm" onClick={clearChat} disabled={!project || messages.length === 0} title="Remove all messages of this project">
        <IconByName name="x" size={11} /> Clear
      </button>
      <span className="ml-auto text-[11px] text-muted">{messages.length} message(s)</span>
    </div>
  );

  // Freebuff-style full chat view: centered thread, plain assistant answers, hero empty state, round composer.
  if (full) {
    const empty = messages.length === 0 && !chatStream;
    return (
      <div className="flex flex-col h-full min-h-0 fb-chat-full">
        <div className="flex items-center gap-2 px-4 py-2.5 border-b border-default shrink-0">
          <span className="inline-flex items-center gap-2 text-sm font-semibold">
            <span className="fb-chat-avatar" style={{ marginTop: 0, width: 22, height: 22, borderRadius: 7 }}>
              <IconByName name="sparkles" size={12} />
            </span>
            DevCrew
          </span>
          <span className="text-xs text-muted truncate">Chat</span>
          {runControls}
        </div>
        {chatTools}
        {notice && <div className="px-4 py-1 text-[11px] text-warn border-b border-default shrink-0">{notice}</div>}

        <div className="flex-1 min-h-0 scroll flex flex-col">
          {empty ? (
            <div className="fb-chat-empty">
              <span className="fb-chat-hero-mark">
                <IconByName name="sparkles" size={22} />
              </span>
              <h2 className="text-xl sm:text-2xl font-semibold tracking-tight mt-3">What can I build for you?</h2>
              <p className="text-sm text-muted max-w-md">
                Ask a question, or describe a task. DevCrew plans, writes code, runs tests and opens the change for your review.
              </p>
              <div className="fb-chat-suggestions">
                {SUGGESTIONS.map((item) => (
                  <button key={item.text} className="fb-chat-suggestion" onClick={() => useSuggestion(item.text)}>
                    <IconByName name={item.icon} size={15} />
                    <span>{item.text}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="fb-chat-thread">
              {messages.map((message) => {
                const isUser = message.role === "user";
                const time = new Date(message.created_at).toLocaleTimeString([], { hour12: false });
                if (isUser) {
                  return (
                    <div key={message.id} className="flex flex-col items-end gap-1.5">
                      <div className="fb-chat-user">{message.content}</div>
                      <AssignedChips items={assignmentsOf(message)} />
                    </div>
                  );
                }
                return (
                  <div key={message.id} className="fb-chat-ai">
                    <span className="fb-chat-avatar">
                      <IconByName name="sparkles" size={14} />
                    </span>
                    <div className="fb-chat-ai-body">
                      <div className="fb-chat-meta">
                        <span className="font-semibold">DevCrew</span>
                        <span>{time}</span>
                        <button
                          className="fb-chat-copy"
                          onClick={() => navigator.clipboard?.writeText(message.content)}
                          title="Copy message"
                        >
                          Copy
                        </button>
                      </div>
                      <Markdown content={message.content} />
                    </div>
                  </div>
                );
              })}
              {chatStream && (
                <div className="fb-chat-ai">
                  <span className="fb-chat-avatar">
                    <IconByName name="sparkles" size={14} />
                  </span>
                  <div className="fb-chat-ai-body">
                    <div className="fb-chat-meta">
                      <span className="font-semibold">DevCrew</span>
                      <span className="fb-chat-typing" aria-label="Replying">
                        <i />
                        <i />
                        <i />
                      </span>
                    </div>
                    <Markdown content={chatStream} />
                  </div>
                </div>
              )}
              {busy === "chat" && (
                <div className="fb-chat-ai">
                  <span className="fb-chat-avatar">
                    <IconByName name="sparkles" size={14} />
                  </span>
                  <div className="fb-chat-ai-body">
                    <Spinner label="Model is replying…" />
                  </div>
                </div>
              )}
              {busy === "run" && <Spinner label="Starting run…" />}
              <div ref={endRef} />
            </div>
          )}
        </div>

        {error && <div className="px-4 py-1 text-xs text-bad shrink-0 text-center">{error}</div>}

        <div className="fb-chat-dock">
          <div className="fb-chat-composer-wrap">
            <div className="fb-composer fb-chat-composer">
              <textarea
                ref={inputRef}
                className="w-full resize-none bg-transparent text-sm outline-none border-none placeholder:text-[var(--muted)]"
                rows={2}
                placeholder="Ask anything, or describe a task to build…"
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={onKeyDown}
                aria-label="Message"
              />
              <div className="flex items-center gap-2 pt-2">
                <select
                  className="fb-chat-mode"
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                  aria-label="Run mode"
                >
                  <option value="act">Act · approve and merge</option>
                  <option value="plan">Plan · approve the plan first</option>
                  <option value="ask">Ask · chat first</option>
                  <option value="autonomous">Autonomous · no approvals</option>
                </select>
                <button
                  className="btn btn-sm whitespace-nowrap ml-auto"
                  disabled={!text.trim() || busy !== null}
                  onClick={startRun}
                  title="Ctrl+Enter"
                >
                  <IconByName name="play" size={12} />
                  Start run
                </button>
                <button
                  className="fb-chat-send"
                  disabled={!text.trim() || busy !== null}
                  onClick={sendChat}
                  title="Send (Enter)"
                  aria-label="Send"
                >
                  <IconByName name="send" size={14} />
                </button>
              </div>
            </div>
            <div className="fb-chat-hint">
              <span><span className="fb-kbd">Enter</span> send</span>
              <span><span className="fb-kbd">Shift</span> + <span className="fb-kbd">Enter</span> new line</span>
              <span><span className="fb-kbd">Ctrl</span> + <span className="fb-kbd">Enter</span> start run</span>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full min-h-0">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-default shrink-0">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
          <IconByName name="sparkles" size={14} />
          Chat
        </span>
        {runControls}
      </div>
      {chatTools}
      {notice && <div className="px-3 py-1 text-[11px] text-warn shrink-0">{notice}</div>}
      <div className="flex-1 min-h-0 scroll px-3 py-3 space-y-2.5">
        {!project && <div className="text-xs text-muted leading-relaxed">Send a message and DevCrew creates a new workspace folder for you.</div>}
        {project && messages.length === 0 && !chatStream && (
          <div className="text-xs text-muted leading-relaxed">
            Ask a question, or describe a task and press <b>Start run</b>. The Manager splits the task, coders work in parallel, then tests, review, security and docs run before your approval.
          </div>
        )}
        {messages.map((message) => {
          const isUser = message.role === "user";
          return (
            <div key={message.id} className={isUser ? "space-y-1.5" : ""}>
              <div className={`rounded-xl px-3 py-2 text-sm ${isUser ? "fb-message-user ml-8" : "fb-message-ai mr-4"}`}>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="inline-flex items-center gap-1.5 text-[10px] text-muted">
                    <IconByName name={isUser ? "user" : "sparkles"} size={10} />
                    {isUser ? "You" : "DevCrew"} · {new Date(message.created_at).toLocaleTimeString([], { hour12: false })}
                  </span>
                  <button
                    className="text-[10px] text-muted hover:text-[var(--text)]"
                    onClick={() => navigator.clipboard?.writeText(message.content)}
                    title="Copy message"
                  >
                    Copy
                  </button>
                </div>
                {isUser ? <div className="whitespace-pre-wrap">{message.content}</div> : <Markdown content={message.content} />}
              </div>
              {isUser && <AssignedChips items={assignmentsOf(message)} />}
            </div>
          );
        })}
        {chatStream && <div className="rounded-xl px-3 py-2 text-sm fb-message-ai mr-4"><Markdown content={chatStream} /></div>}
        {busy === "chat" && <Spinner label="Model is replying…" />}
        {busy === "run" && <Spinner label="Starting run…" />}
        <div ref={endRef} />
      </div>
      {error && <div className="px-3 py-1 text-xs text-bad shrink-0">{error}</div>}
      <div className="p-2 border-t border-default shrink-0">
        <div className="fb-composer p-2">
          <textarea
            className="w-full resize-none bg-transparent text-sm outline-none border-none placeholder:text-[var(--muted)]"
            rows={3}
            placeholder="Describe a task, for example: Add a health check endpoint with a test"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            aria-label="Message"
          />
          <div className="flex items-center gap-2 pt-1">
            <select
              className="input !w-auto text-xs !py-1 max-w-[55%]"
              value={mode}
              onChange={(e) => setMode(e.target.value)}
              aria-label="Run mode"
            >
              <option value="act">Act · approve commands and merge</option>
              <option value="plan">Plan · approve the plan first</option>
              <option value="ask">Ask · chat first</option>
              <option value="autonomous">Autonomous · no approvals, limits apply</option>
            </select>
            <span className="ml-auto hidden sm:inline-flex items-center gap-1 text-[10px] text-muted">
              <span className="fb-kbd">Ctrl</span>
              <span className="fb-kbd">↵</span>
              run
            </span>
            <button className="btn btn-sm whitespace-nowrap" disabled={!text.trim() || busy !== null} onClick={sendChat}>
              <IconByName name="send" size={12} />
              Send
            </button>
            <button className="btn btn-sm btn-primary whitespace-nowrap" disabled={!text.trim() || busy !== null} onClick={startRun} title="Ctrl+Enter">
              <IconByName name="play" size={12} />
              Start run
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
