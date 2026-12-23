import { useEffect, useState } from "react";
import { del, get, post } from "../api";
import type { Agent, Project, Prompt, Run, Template } from "../types";
import AgentBuilder from "./AgentBuilder";
import WorkflowBuilder from "./WorkflowBuilder";
import { Notice } from "./ui";

type Sub = "agents" | "workflows" | "templates" | "prompts";

type Props = {
  agents: Agent[];
  project: Project | null;
  reloadAgents: () => Promise<void> | void;
  onRunStarted: (run: Run) => void;
};

export default function Team({ agents, project, reloadAgents, onRunStarted }: Props) {
  const [sub, setSub] = useState<Sub>("agents");
  const [templates, setTemplates] = useState<Template[]>([]);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [reloadKey, setReloadKey] = useState(0);
  const [selectWorkflow, setSelectWorkflow] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [promptTitle, setPromptTitle] = useState("");
  const [promptTags, setPromptTags] = useState("");
  const [promptBody, setPromptBody] = useState("");
  const [notice, setNotice] = useState("");

  async function loadTemplates() {
    try {
      setTemplates(await get<Template[]>("/api/templates"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }
  async function loadPrompts() {
    try {
      setPrompts(await get<Prompt[]>("/api/prompts"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    loadTemplates();
    loadPrompts();
  }, []);

  async function useTemplate(template: Template) {
    setError("");
    try {
      const created = await post<{ id: string }>("/api/workflows/from-template", { template_id: template.id });
      setSelectWorkflow(created.id);
      setReloadKey((k) => k + 1);
      setSub("workflows");
      setNotice(`Created "${template.name} copy". Edit it, then run it.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function addPrompt() {
    if (!promptTitle.trim() || !promptBody.trim()) return;
    try {
      await post("/api/prompts", { title: promptTitle.trim(), body: promptBody.trim(), tags: promptTags.trim() });
      setPromptTitle(""); setPromptBody(""); setPromptTags("");
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function deletePrompt(id: string) {
    try {
      await del(`/api/prompts/${id}`);
      await loadPrompts();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function copyPrompt(prompt: Prompt) {
    try {
      await navigator.clipboard.writeText(prompt.body);
      setNotice(`Copied "${prompt.title}".`);
    } catch {
      setNotice(`Could not copy. Select the text and copy it yourself.`);
    }
  }

  const SUBS: { id: Sub; label: string }[] = [
    { id: "agents", label: "Agent builder" },
    { id: "workflows", label: "Workflow builder" },
    { id: "templates", label: "Team templates" },
    { id: "prompts", label: "Prompt library" },
  ];

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-6xl mx-auto space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Team</h2>
          <div className="flex gap-1 flex-wrap">
            {SUBS.map((item) => (
              <button key={item.id} className={`btn btn-sm ${sub === item.id ? "btn-primary" : ""}`} onClick={() => { setSub(item.id); setNotice(""); setError(""); setSelectWorkflow(null); }}>
                {item.label}
              </button>
            ))}
          </div>
        </div>
        {error && <Notice tone="bad">{error}</Notice>}
        {notice && <Notice tone="ok">{notice}</Notice>}

        {sub === "agents" && <AgentBuilder agents={agents} onChanged={reloadAgents} />}

        {sub === "workflows" && (
          <WorkflowBuilder agents={agents} project={project} reloadKey={reloadKey} selectId={selectWorkflow} onRunStarted={onRunStarted} />
        )}

        {sub === "templates" && (
          <div className="grid gap-3 md:grid-cols-2">
            {templates.map((template) => (
              <div key={template.id} className="card p-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="font-semibold">{template.name}</div>
                  <span className="badge">{template.graph.nodes.length} steps</span>
                </div>
                <p className="text-xs text-muted mt-1">{template.description}</p>
                <div className="flex flex-wrap gap-1 mt-2">
                  {template.graph.nodes.map((n) => (
                    <span key={n.id} className="badge">{n.title}{n.type === "approval" ? " (approval)" : ""}</span>
                  ))}
                </div>
                <button className="btn btn-sm btn-primary mt-3" onClick={() => useTemplate(template)}>Use template</button>
              </div>
            ))}
          </div>
        )}

        {sub === "prompts" && (
          <div className="grid gap-4 md:grid-cols-[1fr_320px]">
            <div className="space-y-2">
              {prompts.map((prompt) => (
                <div key={prompt.id} className="card p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-sm">{prompt.title}</span>
                    {prompt.builtin ? <span className="badge">built-in</span> : <span className="badge text-ok">custom</span>}
                    {prompt.tags && <span className="text-[11px] text-muted">{prompt.tags}</span>}
                    <div className="ml-auto flex gap-1">
                      <button className="btn btn-sm" onClick={() => copyPrompt(prompt)}>Copy</button>
                      {!prompt.builtin && <button className="btn btn-sm btn-bad" onClick={() => deletePrompt(prompt.id)}>Delete</button>}
                    </div>
                  </div>
                  <pre className="text-xs whitespace-pre-wrap mono panel-2 rounded p-2 mt-2">{prompt.body}</pre>
                </div>
              ))}
            </div>
            <div className="panel-2 border border-default rounded-xl p-3 space-y-2 h-fit">
              <div className="text-xs font-semibold">Add a prompt</div>
              <input className="input" placeholder="Title" value={promptTitle} onChange={(e) => setPromptTitle(e.target.value)} />
              <input className="input" placeholder="Tags (optional)" value={promptTags} onChange={(e) => setPromptTags(e.target.value)} />
              <textarea className="input text-xs resize-y" rows={5} placeholder="Prompt text" value={promptBody} onChange={(e) => setPromptBody(e.target.value)} />
              <button className="btn btn-primary btn-sm" disabled={!promptTitle.trim() || !promptBody.trim()} onClick={addPrompt}>Add prompt</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
