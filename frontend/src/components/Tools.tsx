import { useEffect, useState } from "react";
import { del, get, post } from "../api";
import type { Project } from "../types";
import { Card, Field, Notice } from "./ui";

type McpServer = { id: string; name: string; command: string; args: string[]; env: Record<string, string> };
type McpTool = { name: string; description: string };
type PluginInfo = { name: string; description: string; tools: { name: string; description: string }[]; ok: boolean; error: string };
type Finding = { path: string; line: number; kind: string; sample: string };

export default function Tools({ project }: { project: Project | null }) {
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Web research
  const [webUrl, setWebUrl] = useState("");
  const [webResult, setWebResult] = useState<{ title: string; url: string; text: string; links: { href: string; text: string }[]; note?: string } | null>(null);
  // API test
  const [method, setMethod] = useState("GET");
  const [apiUrl, setApiUrl] = useState("");
  const [apiHeaders, setApiHeaders] = useState("{}");
  const [apiBody, setApiBody] = useState("");
  const [apiResult, setApiResult] = useState<{ status: number; seconds: number; text: string; url: string } | null>(null);
  // DB test
  const [dbPath, setDbPath] = useState("");
  const [dbSql, setDbSql] = useState("SELECT name FROM sqlite_master WHERE type = 'table'");
  const [dbResult, setDbResult] = useState<{ columns: string[]; rows: unknown[][]; row_count: number } | null>(null);
  // Secret scan
  const [scan, setScan] = useState<Finding[] | null>(null);
  // MCP
  const [servers, setServers] = useState<McpServer[]>([]);
  const [mcpName, setMcpName] = useState("");
  const [mcpCommand, setMcpCommand] = useState("");
  const [mcpArgs, setMcpArgs] = useState("[]");
  const [mcpEnv, setMcpEnv] = useState("{}");
  const [mcpTools, setMcpTools] = useState<Record<string, McpTool[]>>({});
  const [mcpToolName, setMcpToolName] = useState<Record<string, string>>({});
  const [mcpToolArgs, setMcpToolArgs] = useState<Record<string, string>>({});
  const [mcpOutput, setMcpOutput] = useState<Record<string, string>>({});
  // Plugins
  const [plugins, setPlugins] = useState<PluginInfo[]>([]);
  const [pluginName, setPluginName] = useState("");
  const [pluginCode, setPluginCode] = useState("");
  const [pluginTool, setPluginTool] = useState<Record<string, string>>({});
  const [pluginArgs, setPluginArgs] = useState<Record<string, string>>({});
  const [pluginOutput, setPluginOutput] = useState<Record<string, string>>({});
  // Browser agent
  const [browserUrl, setBrowserUrl] = useState("");
  const [browserAction, setBrowserAction] = useState("read");
  const [browserSelector, setBrowserSelector] = useState("");
  const [browserValue, setBrowserValue] = useState("");
  const [browserSubmit, setBrowserSubmit] = useState("");
  const [browserBusy, setBrowserBusy] = useState(false);
  const [browserResult, setBrowserResult] = useState<{ title: string; url: string; text: string; links: { href: string; text: string }[]; action?: string } | null>(null);

  async function load() {
    try {
      const [m, p] = await Promise.all([get<McpServer[]>("/api/mcp/servers"), get<PluginInfo[]>("/api/plugins")]);
      setServers(m);
      setPlugins(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }
  useEffect(() => { load(); }, []);

  function ok(text: string) { setNotice(text); setError(""); }
  function fail(err: unknown) { setError(err instanceof Error ? err.message : String(err)); setNotice(""); }

  async function runWeb() {
    if (!webUrl.trim()) return;
    try {
      setWebResult(await post("/api/tools/web-research", { url: webUrl.trim() }));
      setError("");
    } catch (err) { fail(err); }
  }

  async function runBrowser() {
    if (!browserUrl.trim()) return;
    setBrowserBusy(true);
    try {
      setBrowserResult(await post("/api/tools/browser", {
        action: browserAction, url: browserUrl.trim(), selector: browserSelector.trim(),
        value: browserValue, submit_selector: browserSubmit.trim(),
      }));
      setError("");
    } catch (err) { fail(err); } finally { setBrowserBusy(false); }
  }

  async function runApi() {
    if (!apiUrl.trim()) return;
    try {
      const headers = JSON.parse(apiHeaders || "{}");
      let body: unknown = null;
      if (apiBody.trim()) {
        try { body = JSON.parse(apiBody); } catch { body = apiBody; }
      }
      setApiResult(await post("/api/tools/api-test", { method, url: apiUrl.trim(), headers, body }));
      setError("");
    } catch (err) { fail(err); }
  }

  async function runDb() {
    if (!project || !dbPath.trim()) return;
    try {
      setDbResult(await post("/api/tools/db-test", { project_id: project.id, path: dbPath.trim(), sql: dbSql }));
      setError("");
    } catch (err) { fail(err); }
  }

  async function runScan() {
    if (!project) return;
    try {
      const result = await get<{ findings: Finding[]; count: number }>(`/api/projects/${project.id}/secret-scan`);
      setScan(result.findings);
      ok(result.count === 0 ? "No secrets found in the project files." : `Found ${result.count} possible secret(s).`);
    } catch (err) { fail(err); }
  }

  async function addMcp() {
    try {
      await post("/api/mcp/servers", { name: mcpName.trim(), command: mcpCommand.trim(), args: JSON.parse(mcpArgs || "[]"), env: JSON.parse(mcpEnv || "{}") });
      setMcpName(""); setMcpCommand(""); setMcpArgs("[]"); setMcpEnv("{}");
      await load();
      ok("MCP server saved.");
    } catch (err) { fail(err); }
  }

  async function listMcpTools(id: string) {
    try {
      const result = await post<{ tools: McpTool[]; server?: { name?: string } }>(`/api/mcp/servers/${id}/tools`);
      setMcpTools((prev) => ({ ...prev, [id]: result.tools }));
      ok(`Connected. ${result.tools.length} tool(s) offered by this server.`);
    } catch (err) { fail(err); }
  }

  async function callMcp(id: string) {
    try {
      let args: Record<string, unknown> = {};
      try { args = JSON.parse(mcpToolArgs[id] || "{}"); } catch { throw new Error("Tool arguments must be valid JSON"); }
      const result = await post<{ text: string; isError: boolean }>(`/api/mcp/servers/${id}/call`, { tool: (mcpToolName[id] || "").trim(), arguments: args });
      setMcpOutput((prev) => ({ ...prev, [id]: (result.isError ? "Error: " : "") + result.text }));
    } catch (err) { fail(err); }
  }

  async function removeMcp(id: string) {
    await del(`/api/mcp/servers/${id}`);
    await load();
  }

  async function addPlugin() {
    try {
      await post("/api/plugins", { name: pluginName.trim(), code: pluginCode });
      setPluginName(""); setPluginCode("");
      await load();
      ok("Plugin saved.");
    } catch (err) { fail(err); }
  }

  async function callPlugin(name: string) {
    try {
      let args: Record<string, unknown> = {};
      try { args = JSON.parse(pluginArgs[name] || "{}"); } catch { throw new Error("Tool arguments must be valid JSON"); }
      const result = await post<{ result: string }>(`/api/plugins/${name}/call`, { tool: (pluginTool[name] || "run").trim(), args });
      setPluginOutput((prev) => ({ ...prev, [name]: result.result }));
    } catch (err) { fail(err); }
  }

  async function removePlugin(name: string) {
    try {
      await del(`/api/plugins/${name}`);
      await load();
      ok(`Plugin "${name}" removed.`);
    } catch (err) { fail(err); }
  }

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-6xl mx-auto space-y-4">
        <h2 className="font-semibold">Tools, research and plugins</h2>
        {error && <Notice tone="bad">{error}</Notice>}
        {notice && <Notice tone="ok">{notice}</Notice>}
        <Notice>
          Web and API tools respect the network allow list in Settings. Empty list = all hosts allowed.
          Page text is data, not instructions. MCP servers and plugins run local commands and code that you choose; install only what you trust.
        </Notice>

        <Card title="Browser agent (headless Chromium)">
          <p className="text-xs text-muted mb-2">Opens a page in headless Chromium, reads text and links, or clicks and fills fields. Follows the network allow list. Page text is data, not instructions.</p>
          <div className="grid gap-2 md:grid-cols-[140px_2fr_1fr_auto] items-end">
            <Field label="Action">
              <select className="input" value={browserAction} onChange={(e) => setBrowserAction(e.target.value)}>
                <option value="read">Read page</option>
                <option value="click">Click element</option>
                <option value="fill">Fill field</option>
              </select>
            </Field>
            <Field label="URL"><input className="input mono" placeholder="https://example.com" value={browserUrl} onChange={(e) => setBrowserUrl(e.target.value)} /></Field>
            {browserAction !== "read" && <Field label="CSS selector"><input className="input mono" placeholder="button#submit" value={browserSelector} onChange={(e) => setBrowserSelector(e.target.value)} /></Field>}
            {browserAction === "fill" && <Field label="Text to type"><input className="input" value={browserValue} onChange={(e) => setBrowserValue(e.target.value)} /></Field>}
            {browserAction === "fill" && <Field label="Submit selector (optional; else Enter)"><input className="input mono" placeholder="button[type=submit]" value={browserSubmit} onChange={(e) => setBrowserSubmit(e.target.value)} /></Field>}
            <button className="btn btn-sm btn-primary mb-3" disabled={browserBusy || !browserUrl.trim()} onClick={runBrowser}>{browserBusy ? "Working…" : "Run browser action"}</button>
          </div>
          {browserResult && (
            <div className="mt-2 space-y-2 text-xs">
              <div className="font-semibold">{browserResult.title || browserResult.url}</div>
              <div className="text-muted break-all">{browserResult.url}</div>
              <pre className="panel-2 border border-default rounded p-2 max-h-64 overflow-auto whitespace-pre-wrap">{browserResult.text.slice(0, 5000)}</pre>
              {browserResult.links.length > 0 && (
                <div className="text-muted">Links: {browserResult.links.slice(0, 10).map((link) => link.href).join(" · ")}</div>
              )}
            </div>
          )}
        </Card>

        <div className="grid gap-4 md:grid-cols-2">
          <Card title="Web research">
            <Field label="Page URL" hint="Fetches the page and turns the HTML into readable text and links.">
              <input className="input mono" placeholder="https://example.com/article" value={webUrl} onChange={(e) => setWebUrl(e.target.value)} />
            </Field>
            <button className="btn btn-sm btn-primary" disabled={!webUrl.trim()} onClick={runWeb}>Fetch page</button>
            {webResult && (
              <div className="mt-3 space-y-2 text-xs">
                <div className="font-semibold">{webResult.title || webResult.url}</div>
                <pre className="panel-2 border border-default rounded p-2 max-h-56 overflow-auto whitespace-pre-wrap">{webResult.text.slice(0, 4000)}</pre>
                {webResult.links.length > 0 && (
                  <div className="text-muted">Links: {webResult.links.slice(0, 8).map((link) => link.href).join(" · ")}</div>
                )}
                {webResult.note && <div className="text-warn">{webResult.note}</div>}
              </div>
            )}
          </Card>

          <Card title="API test">
            <div className="grid grid-cols-[100px_1fr] gap-2 mb-2">
              <select className="input" value={method} onChange={(e) => setMethod(e.target.value)} aria-label="HTTP method">
                {["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"].map((m) => <option key={m}>{m}</option>)}
              </select>
              <input className="input mono" placeholder="http://127.0.0.1:8000/api/health" value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} />
            </div>
            <Field label="Headers (JSON)" hint="Optional. Do not paste secrets that you do not want stored in the browser field.">
              <input className="input mono text-xs" value={apiHeaders} onChange={(e) => setApiHeaders(e.target.value)} />
            </Field>
            <Field label="Body (JSON or text)">
              <textarea className="input mono text-xs resize-y" rows={2} value={apiBody} onChange={(e) => setApiBody(e.target.value)} />
            </Field>
            <button className="btn btn-sm btn-primary" disabled={!apiUrl.trim()} onClick={runApi}>Send request</button>
            {apiResult && (
              <div className="mt-3 text-xs space-y-1">
                <div className={apiResult.status < 400 ? "text-ok" : "text-bad"}>HTTP {apiResult.status} · {apiResult.seconds}s · {apiResult.url}</div>
                <pre className="panel-2 border border-default rounded p-2 max-h-48 overflow-auto whitespace-pre-wrap">{apiResult.text.slice(0, 3000)}</pre>
              </div>
            )}
          </Card>

          <Card title="Database test (SQLite)">
            {!project && <Notice>Open a project to test a database file in it.</Notice>}
            {project && (
              <>
                <Field label="Database file inside the project" hint="Only .sqlite, .sqlite3 and .db files inside the selected project folder.">
                  <input className="input mono" placeholder="app.sqlite" value={dbPath} onChange={(e) => setDbPath(e.target.value)} />
                </Field>
                <Field label="Read query (SELECT, PRAGMA, WITH)">
                  <textarea className="input mono text-xs resize-y" rows={2} value={dbSql} onChange={(e) => setDbSql(e.target.value)} />
                </Field>
                <button className="btn btn-sm btn-primary" disabled={!dbPath.trim() || !dbSql.trim()} onClick={runDb}>Run query</button>
                {dbResult && (
                  <div className="mt-3 overflow-auto max-h-56 border border-default rounded">
                    <table className="w-full text-xs">
                      <thead><tr className="text-muted text-left">{dbResult.columns.map((column) => <th key={column} className="px-2 py-1 border-b border-default">{column}</th>)}</tr></thead>
                      <tbody>
                        {dbResult.rows.map((row, index) => (
                          <tr key={index} className="border-b border-default">{row.map((cell, cellIndex) => <td key={cellIndex} className="px-2 py-1 mono">{String(cell)}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                    <div className="text-[11px] text-muted px-2 py-1">{dbResult.row_count} row(s)</div>
                  </div>
                )}
              </>
            )}
          </Card>

          <Card title="Secret scan">
            <p className="text-xs text-muted mb-2">Scans project files for API keys, tokens, private keys and hard-coded passwords. Findings are masked.</p>
            {!project && <Notice>Open a project to scan it.</Notice>}
            {project && <button className="btn btn-sm btn-primary" onClick={runScan}>Scan project</button>}
            {scan && scan.length === 0 && <div className="text-xs text-ok mt-2">No secrets found.</div>}
            {scan && scan.map((finding, index) => (
              <div key={index} className="text-xs border-t border-default py-1 flex gap-2 mt-2">
                <span className="font-semibold">{finding.path}:{finding.line}</span>
                <span className="text-bad">{finding.kind}</span>
                <span className="ml-auto mono text-muted">{finding.sample}</span>
              </div>
            ))}
          </Card>
        </div>

        <Card title="MCP servers">
          <p className="text-xs text-muted mb-2">Connect a Model Context Protocol server over stdio (command + arguments). DevCrew lists its tools and calls them.</p>
          <div className="grid gap-2 md:grid-cols-[160px_1fr_1fr_1fr_auto] items-end mb-3">
            <Field label="Name"><input className="input" placeholder="filesystem" value={mcpName} onChange={(e) => setMcpName(e.target.value)} /></Field>
            <Field label="Command"><input className="input mono" placeholder="npx" value={mcpCommand} onChange={(e) => setMcpCommand(e.target.value)} /></Field>
            <Field label="Args (JSON list)"><input className="input mono text-xs" value={mcpArgs} onChange={(e) => setMcpArgs(e.target.value)} /></Field>
            <Field label="Env (JSON object)"><input className="input mono text-xs" value={mcpEnv} onChange={(e) => setMcpEnv(e.target.value)} /></Field>
            <button className="btn btn-sm btn-primary mb-3" disabled={!mcpName.trim() || !mcpCommand.trim()} onClick={addMcp}>Add server</button>
          </div>
          {servers.length === 0 && <div className="text-xs text-muted">No MCP servers yet.</div>}
          {servers.map((server) => (
            <div key={server.id} className="border border-default rounded-lg p-3 mb-2 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-sm">{server.name}</span>
                <span className="mono text-[11px] text-muted break-all">{server.command} {server.args.join(" ")}</span>
                <div className="ml-auto flex gap-1">
                  <button className="btn btn-sm" onClick={() => listMcpTools(server.id)}>List tools</button>
                  <button className="btn btn-sm btn-bad" onClick={() => removeMcp(server.id)}>Delete</button>
                </div>
              </div>
              {mcpTools[server.id] && (
                <div className="flex flex-wrap gap-1">
                  {mcpTools[server.id].map((tool) => (
                    <button key={tool.name} className="badge" title={tool.description} onClick={() => setMcpToolName((prev) => ({ ...prev, [server.id]: tool.name }))}>{tool.name}</button>
                  ))}
                </div>
              )}
              <div className="grid gap-2 md:grid-cols-[160px_1fr_auto]">
                <input className="input mono text-xs" placeholder="Tool name" value={mcpToolName[server.id] || ""} onChange={(e) => setMcpToolName((prev) => ({ ...prev, [server.id]: e.target.value }))} />
                <input className="input mono text-xs" placeholder='Arguments JSON, e.g. {"path": "/tmp"}' value={mcpToolArgs[server.id] || ""} onChange={(e) => setMcpToolArgs((prev) => ({ ...prev, [server.id]: e.target.value }))} />
                <button className="btn btn-sm" disabled={!(mcpToolName[server.id] || "").trim()} onClick={() => callMcp(server.id)}>Call tool</button>
              </div>
              {mcpOutput[server.id] && <pre className="panel-2 border border-default rounded p-2 text-xs whitespace-pre-wrap max-h-40 overflow-auto">{mcpOutput[server.id]}</pre>}
            </div>
          ))}
        </Card>

        <Card title="Plugins">
          <p className="text-xs text-muted mb-2">
            A plugin is a Python file in the DevCrew data folder. It defines NAME, DESCRIPTION, TOOLS and <span className="mono">call(tool, args)</span>. Plugins run in the DevCrew process; only add code you trust.
          </p>
          <div className="grid gap-2 md:grid-cols-[180px_1fr_1fr_auto] items-end mb-3">
            <Field label="Plugin name"><input className="input mono" placeholder="my-plugin" value={pluginName} onChange={(e) => setPluginName(e.target.value)} /></Field>
            <Field label="Code"><textarea className="input mono text-xs resize-y" rows={4} placeholder={'NAME = "my-plugin"\nDESCRIPTION = "What it does"\nTOOLS = [{"name": "hello", "description": "Say hello"}]\ndef call(tool, args):\n    return "hello " + str(args.get("who", "world"))'} value={pluginCode} onChange={(e) => setPluginCode(e.target.value)} /></Field>
            <div />
            <button className="btn btn-sm btn-primary mb-3" disabled={!pluginName.trim() || !pluginCode.trim()} onClick={addPlugin}>Save plugin</button>
          </div>
          {plugins.length === 0 && <div className="text-xs text-muted">No plugins yet.</div>}
          {plugins.map((plugin) => (
            <div key={plugin.name} className="border border-default rounded-lg p-3 mb-2 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-sm">{plugin.name}</span>
                <span className={`badge ${plugin.ok ? "text-ok" : "text-bad"}`}>{plugin.ok ? "loaded" : "load error"}</span>
                <span className="text-xs text-muted">{plugin.ok ? plugin.description : plugin.error}</span>
                <button className="btn btn-sm btn-bad ml-auto" onClick={() => removePlugin(plugin.name)}>Delete</button>
              </div>
              {plugin.ok && (
                <>
                  <div className="flex flex-wrap gap-1">
                    {plugin.tools.map((tool) => (
                      <button key={tool.name} className="badge" title={tool.description} onClick={() => setPluginTool((prev) => ({ ...prev, [plugin.name]: tool.name }))}>{tool.name}</button>
                    ))}
                  </div>
                  <div className="grid gap-2 md:grid-cols-[160px_1fr_auto]">
                    <input className="input mono text-xs" placeholder="Tool name" value={pluginTool[plugin.name] || ""} onChange={(e) => setPluginTool((prev) => ({ ...prev, [plugin.name]: e.target.value }))} />
                    <input className="input mono text-xs" placeholder='Arguments JSON, e.g. {"who": "Ada"}' value={pluginArgs[plugin.name] || ""} onChange={(e) => setPluginArgs((prev) => ({ ...prev, [plugin.name]: e.target.value }))} />
                    <button className="btn btn-sm" disabled={!(pluginTool[plugin.name] || "").trim()} onClick={() => callPlugin(plugin.name)}>Call plugin</button>
                  </div>
                  {pluginOutput[plugin.name] && <pre className="panel-2 border border-default rounded p-2 text-xs whitespace-pre-wrap max-h-40 overflow-auto">{pluginOutput[plugin.name]}</pre>}
                </>
              )}
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
