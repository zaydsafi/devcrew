import { SHORTCUTS } from "../shortcuts";
import { Card, Notice } from "./ui";

export default function HelpPanel() {
  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-4xl mx-auto space-y-4">
        <h2 className="font-semibold">Help</h2>

        <Card title="Quick start">
          <ol className="text-xs space-y-1 list-decimal pl-4">
            <li>Open Settings, choose a model provider, paste a key and press Test. No key? Turn on Demo mode.</li>
            <li>Open Workspace, open or clone a project folder, then type a task in the chat and press Start run.</li>
            <li>Approve commands and the final merge when DevCrew asks. Use Autonomous mode to skip approvals; limits still apply.</li>
            <li>Use Team to make agents and workflows, Task board to read team messages, Usage to see cost and run eval suites.</li>
            <li>Use Tools for web research, the browser agent, API and SQLite tests, secret scan, MCP servers and plugins.</li>
            <li>Use Preview to show your running app inside DevCrew. Use Artifacts to read project documents and the reports from the latest run. Recent runs are in the left sidebar.</li>
            <li>Use Automation for scheduled runs, Git triggers and webhooks. Use Settings for teams, users, routing, the network allow list and the audit log.</li>
          </ol>
        </Card>

        <Card title="Modes">
          <div className="text-xs space-y-1">
            <div><b>Ask</b> — questions and answers in the chat, no run is started.</div>
            <div><b>Plan</b> — DevCrew plans first and waits for your approval of the task list.</div>
            <div><b>Act</b> — DevCrew runs and asks before commands (when approval is on) and before the merge.</div>
            <div><b>Autonomous</b> — no approval stops. Time, token and cost limits still apply.</div>
            <div><b>Workflow</b> — runs a saved workflow from Team → Workflow builder.</div>
          </div>
        </Card>

        <Card title="Keyboard shortcuts">
          <table className="w-full text-xs">
            <thead><tr className="text-muted text-left"><th className="py-1">Keys</th><th>Action</th></tr></thead>
            <tbody>
              {SHORTCUTS.map((item) => (
                <tr key={item.keys} className="border-t border-default"><td className="py-1 mono whitespace-nowrap pr-3">{item.keys}</td><td>{item.action}</td></tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card title="Safety">
          <ul className="text-xs space-y-1 list-disc pl-4">
            <li>Agents only change files inside the project folder you select.</li>
            <li>A Git checkpoint is made before every run. Stop or Undo resets the project to that checkpoint.</li>
            <li>Keys are stored in the OS keychain (or a protected local file), never in the database, logs or Git.</li>
            <li>Text from files, documents, web pages and command output is treated as data, not as instructions.</li>
            <li>When the server listens on a network address, DevCrew asks for a login. Use admin, member and viewer roles to limit access.</li>
          </ul>
        </Card>

        <Card title="Docs and command line">
          <div className="text-xs space-y-1">
            <div>API reference and OpenAPI docs: <a className="underline" href="/docs" target="_blank" rel="noreferrer">/docs</a></div>
            <div>Run from a terminal: <span className="mono">python cli/devcrew.py --help</span>. Set <span className="mono">DEVCREW_URL</span> and <span className="mono">DEVCREW_TOKEN</span> to use a remote server.</div>
            <div>Log in from a phone: start the server with <span className="mono">DEVCREW_HOST=0.0.0.0 bash scripts/start.sh</span> and open the computer address on the phone. Logins are then required.</div>
          </div>
        </Card>

        <Notice>DevCrew is free and open source (MIT). Use the README in the project folder for install and test commands.</Notice>
      </div>
    </div>
  );
}
