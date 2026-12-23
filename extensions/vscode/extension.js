// DevCrew VS Code extension. No npm dependencies: it calls the local DevCrew REST API.
const vscode = require("vscode");
const http = require("http");
const https = require("https");

function config() {
  const cfg = vscode.workspace.getConfiguration("devcrew");
  return { url: cfg.get("url", "http://127.0.0.1:8000").replace(/\/+$/, ""), token: cfg.get("token", ""), mode: cfg.get("mode", "act") };
}

function request(method, path, body) {
  const { url, token } = config();
  return new Promise((resolve, reject) => {
    let target;
    try {
      target = new URL(url + path);
    } catch (err) {
      reject(new Error("Bad devcrew.url setting"));
      return;
    }
    const client = target.protocol === "https:" ? https : http;
    const data = body === undefined ? null : Buffer.from(JSON.stringify(body));
    const headers = { "Content-Type": "application/json" };
    if (data) headers["Content-Length"] = data.length;
    if (token) headers["Authorization"] = "Bearer " + token;
    const req = client.request(target, { method, headers }, (res) => {
      let text = "";
      res.on("data", (chunk) => (text += chunk));
      res.on("end", () => {
        let parsed = null;
        try { parsed = text ? JSON.parse(text) : null; } catch { parsed = text; }
        if (res.statusCode >= 400) {
          const detail = parsed && parsed.detail ? parsed.detail : text || res.statusMessage;
          reject(new Error(String(detail)));
        } else {
          resolve(parsed);
        }
      });
    });
    req.on("error", (err) => reject(new Error("Cannot reach DevCrew at " + url + ": " + err.message)));
    req.setTimeout(30000, () => req.destroy(new Error("Request timed out")));
    if (data) req.write(data);
    req.end();
  });
}

function folderPath() {
  const folders = vscode.workspace.workspaceFolders;
  if (!folders || folders.length === 0) return "";
  return folders[0].uri.fsPath;
}

async function startRun() {
  const folder = folderPath();
  if (!folder) {
    vscode.window.showErrorMessage("Open a project folder first.");
    return;
  }
  const requestText = await vscode.window.showInputBox({ prompt: "What should DevCrew do?", placeHolder: "Add tests for the login flow" });
  if (!requestText) return;
  try {
    const project = await request("POST", "/api/projects/open", { path: folder });
    const mode = config().mode;
    const run = await request("POST", "/api/runs", { project_id: project.id, request: requestText, mode });
    vscode.window.showInformationMessage(`DevCrew run started (${mode}): ${run.id.slice(0, 8)}`);
  } catch (err) {
    vscode.window.showErrorMessage("DevCrew: " + err.message);
  }
}

async function stopAll() {
  try {
    const result = await request("POST", "/api/runs/stop-all", {});
    vscode.window.showInformationMessage(`DevCrew stopped ${result.stopped || 0} active run(s).`);
  } catch (err) {
    vscode.window.showErrorMessage("DevCrew: " + err.message);
  }
}

function openInBrowser() {
  vscode.env.openExternal(vscode.Uri.parse(config().url));
}

async function refreshStatus(item) {
  try {
    const runs = await request("GET", "/api/runs");
    const active = runs.filter((run) => ["running", "needs_approval", "paused"].includes(run.status));
    item.text = active.length ? `DevCrew: ${active[0].status.replace("_", " ")}` : "DevCrew: idle";
    item.tooltip = active.length ? `${active.length} active run(s)` : "No active runs";
  } catch {
    item.text = "DevCrew: offline";
    item.tooltip = "Cannot reach the DevCrew server. Start it with scripts/start.sh.";
  }
}

function activate(context) {
  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  status.command = "devcrew.openInBrowser";
  status.show();
  context.subscriptions.push(status);
  refreshStatus(status);
  const timer = setInterval(() => refreshStatus(status), 15000);
  context.subscriptions.push({ dispose: () => clearInterval(timer) });
  context.subscriptions.push(vscode.commands.registerCommand("devcrew.runTask", startRun));
  context.subscriptions.push(vscode.commands.registerCommand("devcrew.stopAll", stopAll));
  context.subscriptions.push(vscode.commands.registerCommand("devcrew.openInBrowser", openInBrowser));
}

function deactivate() {}

module.exports = { activate, deactivate };
