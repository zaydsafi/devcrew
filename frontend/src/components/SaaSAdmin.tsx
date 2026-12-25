import { useCallback, useEffect, useState } from "react";
import { del, get, post, put } from "../api";
import { Card, Notice, Spinner } from "./ui";
import { IconByName } from "./Icons";

type Usage = { projects?: number; members?: number; runs_this_month?: number; tokens_this_month?: number; cost_this_month?: number };
type TeamRow = { id: string; name: string; plan: string; created_at?: string; usage?: Usage; user_count?: number; project_count?: number };
type UserRow = { id: string; username: string; role: string; team_id?: string; disabled?: boolean; created_at?: string };
type AuditRow = { id: string; actor: string; action: string; target: string; status: number; created_at: string };
type FailedRun = { id: string; project_id: string; request: string; error: string; updated_at: string };
type Plan = {
  name: string; label: string; price_usd: number; projects: number | null; members: number | null;
  runs_per_month: number | null; tokens_per_month: number | null; automation?: boolean; autonomous?: boolean;
};
type Overview = {
  totals: Record<string, number>;
  teams: TeamRow[];
  recent_users: UserRow[];
  plans: Plan[];
  plans_count: Record<string, number>;
  new_users_week: number;
  new_teams_week: number;
  failed_runs: FailedRun[];
  recent_audit: AuditRow[];
  settings: { allow_signup: boolean };
  month_start: string;
};

function money(value: number): string {
  return `$${Number(value || 0).toFixed(2)}`;
}

function limit(value?: number | null): string {
  return value === null || value === undefined ? "no limit" : String(value);
}

export default function SaaSAdmin() {
  const [data, setData] = useState<Overview | null>(null);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [search, setSearch] = useState("");
  const [newUser, setNewUser] = useState({ username: "", password: "", role: "member", team_id: "" });
  const [tempPassword, setTempPassword] = useState("");

  const load = useCallback(async () => {
    try {
      const [overview, userRows, planRows] = await Promise.all([
        get<Overview>("/api/admin/overview"),
        get<UserRow[]>("/api/users"),
        get<Plan[]>("/api/plans"),
      ]);
      setData(overview);
      setUsers(userRows);
      setPlans(planRows);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function act(label: string, action: () => Promise<unknown>, done: string) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(done);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function setPlan(teamId: string, plan: string) {
    await act(`plan-${teamId}`, () => put(`/api/teams/${teamId}`, { plan }), `The team plan is now ${plan}.`);
  }

  async function addUser() {
    await act(
      "add-user",
      () => post("/api/users", { ...newUser, username: newUser.username.trim().toLowerCase() }),
      `The account ${newUser.username.trim().toLowerCase()} is made.`,
    );
    setNewUser({ username: "", password: "", role: "member", team_id: "" });
  }

  async function updateUser(user: UserRow, values: Partial<UserRow>) {
    await act(
      `user-${user.id}`,
      () => put(`/api/users/${user.id}`, values),
      `Saved the account ${user.username}.`,
    );
  }

  async function resetPassword(user: UserRow) {
    setBusy(`reset-${user.id}`);
    setError("");
    setNotice("");
    try {
      const result = await post<{ password: string }>(`/api/admin/users/${user.id}/password`);
      setTempPassword(`${user.username}: ${result.password}`);
      setNotice(`New password for ${user.username}. Copy it now; it is not shown again.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function removeUser(user: UserRow) {
    if (!window.confirm(`Delete the account ${user.username}? This cannot be undone.`)) return;
    await act(`delete-${user.id}`, () => del(`/api/users/${user.id}`), `Deleted ${user.username}.`);
  }

  if (!data) {
    return (
      <div className="flex-1 flex items-center justify-center p-6">
        {error ? <Notice tone="bad">{error}</Notice> : <Spinner label="Loading the SaaS dashboard…" />}
      </div>
    );
  }

  const totals = data.totals;
  const planNames = plans.map((plan) => plan.name);
  const shownUsers = search.trim()
    ? users.filter((user) => `${user.username} ${user.role} ${user.team_id || ""}`.toLowerCase().includes(search.trim().toLowerCase()))
    : users;

  return (
    <div className="flex-1 scroll p-4">
      <div className="max-w-7xl mx-auto space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">SaaS dashboard</h2>
          <span className="badge">admin only</span>
          <span className="text-xs text-muted">Month starts {data.month_start.slice(0, 10)}</span>
          <button className="btn btn-sm ml-auto" onClick={load}>Refresh</button>
        </div>

        {error && <Notice tone="bad">{error}</Notice>}
        {notice && <Notice tone="ok">{notice}</Notice>}
        {tempPassword && (
          <Notice tone="warn">
            Temporary password — {tempPassword}. Give it to the person, then ask them to change it in Settings.
          </Notice>
        )}

        <div className="grid gap-2 grid-cols-2 md:grid-cols-4 xl:grid-cols-6">
          {[
            { label: "Users", value: String(totals.users ?? 0), note: `${totals.active_users ?? 0} active · +${data.new_users_week} this week` },
            { label: "Teams", value: String(totals.teams ?? 0), note: `+${data.new_teams_week} this week` },
            { label: "Projects", value: String(totals.projects ?? 0), note: "all teams" },
            { label: "Runs", value: String(totals.runs ?? 0), note: `${totals.runs_this_month ?? 0} this month` },
            { label: "Tokens this month", value: Number(totals.tokens_this_month ?? 0).toLocaleString(), note: `${Number(totals.tokens ?? 0).toLocaleString()} all time` },
            { label: "Spend this month", value: money(Number(totals.cost_this_month_usd ?? 0)), note: `${money(Number(totals.cost_usd ?? 0))} all time` },
          ].map((item) => (
            <div key={item.label} className="card p-3">
              <div className="text-[11px] text-muted">{item.label}</div>
              <div className="text-lg font-semibold">{item.value}</div>
              <div className="text-[10px] text-muted">{item.note}</div>
            </div>
          ))}
        </div>

        <Card title="Plans in use" right={<span className="text-xs text-muted">{Object.entries(data.plans_count).map(([name, count]) => `${name}: ${count}`).join(" · ")}</span>}>
          <div className="grid gap-2 md:grid-cols-4">
            {plans.map((plan) => (
              <div key={plan.name} className="panel-2 border border-default rounded-lg p-3">
                <div className="flex items-center justify-between">
                  <div className="font-semibold text-sm">{plan.label}</div>
                  <span className="text-xs text-muted">{plan.price_usd ? `$${plan.price_usd}/mo` : "no price"}</span>
                </div>
                <div className="text-[11px] text-muted">runs {limit(plan.runs_per_month)}/mo · tokens {(plan.tokens_per_month ?? 0).toLocaleString()}</div>
                <div className="text-[11px] text-muted">members {limit(plan.members)} · projects {limit(plan.projects)}</div>
                <div className="text-xs mt-1">{data.plans_count[plan.name] || 0} team(s)</div>
              </div>
            ))}
          </div>
        </Card>

        <Card title={`Teams (${data.teams.length})`}>
          <div className="overflow-auto">
            <table className="w-full text-xs">
              <thead className="text-muted text-left">
                <tr><th className="py-1">Team</th><th>Plan</th><th>Runs this month</th><th>Tokens</th><th>Created</th></tr>
              </thead>
              <tbody>
                {data.teams.map((team) => (
                  <tr key={team.id} className="border-t border-default">
                    <td className="py-1.5 pr-2">
                      <div className="font-semibold">{team.name}</div>
                      <div className="text-[10px] text-muted mono">{team.id}</div>
                    </td>
                    <td className="pr-2">
                      <select
                        className="input !w-auto text-xs !py-1"
                        value={team.plan}
                        disabled={busy === `plan-${team.id}`}
                        onChange={(event) => setPlan(team.id, event.target.value)}
                        aria-label={`Plan for ${team.name}`}
                      >
                        {planNames.map((name) => <option key={name} value={name}>{name}</option>)}
                      </select>
                    </td>
                    <td className="pr-2">{team.usage?.runs_this_month ?? 0} / {limit(plans.find((plan) => plan.name === team.plan)?.runs_per_month ?? null)}</td>
                    <td className="pr-2">{Number(team.usage?.tokens_this_month ?? 0).toLocaleString()}</td>
                    <td className="text-muted">{(team.created_at || "").slice(0, 10)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title={`Accounts (${users.length})`} right={<input className="input text-xs !w-56" placeholder="Find a user" value={search} onChange={(event) => setSearch(event.target.value)} />}>
          <div className="overflow-auto">
            <table className="w-full text-xs">
              <thead className="text-muted text-left">
                <tr><th className="py-1">User</th><th>Role</th><th>Team</th><th>Status</th><th className="text-right">Actions</th></tr>
              </thead>
              <tbody>
                {shownUsers.map((user) => (
                  <tr key={user.id} className="border-t border-default">
                    <td className="py-1.5 pr-2">
                      <div className="font-semibold">{user.username}</div>
                      <div className="text-[10px] text-muted">{(user.created_at || "").slice(0, 10)}</div>
                    </td>
                    <td className="pr-2">
                      <select className="input !w-auto text-xs !py-1" value={user.role} onChange={(event) => updateUser(user, { role: event.target.value })} aria-label={`Role for ${user.username}`}>
                        <option value="admin">admin</option>
                        <option value="member">member</option>
                        <option value="viewer">viewer</option>
                      </select>
                    </td>
                    <td className="pr-2">
                      <select className="input !w-auto text-xs !py-1" value={user.team_id || "default"} onChange={(event) => updateUser(user, { team_id: event.target.value })} aria-label={`Team for ${user.username}`}>
                        {data.teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                      </select>
                    </td>
                    <td className="pr-2">{user.disabled ? <span className="text-bad">off</span> : <span className="text-ok">active</span>}</td>
                    <td className="text-right space-x-1 whitespace-nowrap">
                      <button className="btn btn-sm" disabled={busy === `reset-${user.id}`} onClick={() => resetPassword(user)}>Reset password</button>
                      <button className="btn btn-sm" onClick={() => updateUser(user, { disabled: !user.disabled })}>{user.disabled ? "Enable" : "Disable"}</button>
                      <button className="btn btn-sm btn-bad" onClick={() => removeUser(user)}>Delete</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shownUsers.length === 0 && <div className="text-xs text-muted py-2">No account matches.</div>}
          </div>

          <div className="mt-3 panel-2 border border-default rounded-lg p-3">
            <div className="text-xs font-semibold mb-2">Add an account</div>
            <div className="flex flex-wrap gap-2">
              <input className="input !w-40 text-xs" placeholder="User name" value={newUser.username} onChange={(event) => setNewUser({ ...newUser, username: event.target.value })} />
              <input className="input !w-48 text-xs" placeholder="Password (10+ characters)" type="password" value={newUser.password} onChange={(event) => setNewUser({ ...newUser, password: event.target.value })} />
              <select className="input !w-auto text-xs" value={newUser.role} onChange={(event) => setNewUser({ ...newUser, role: event.target.value })} aria-label="New user role">
                <option value="member">member</option>
                <option value="viewer">viewer</option>
                <option value="admin">admin</option>
              </select>
              <select className="input !w-auto text-xs" value={newUser.team_id} onChange={(event) => setNewUser({ ...newUser, team_id: event.target.value })} aria-label="New user team">
                <option value="">Default team</option>
                {data.teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
              </select>
              <button className="btn btn-sm btn-primary" disabled={busy === "add-user" || newUser.username.trim().length < 2 || newUser.password.length < 10} onClick={addUser}>
                <IconByName name="user" size={12} /> Create
              </button>
            </div>
            <div className="text-[11px] text-muted mt-1">The password needs at least 10 characters. A new account starts on the team plan.</div>
          </div>
        </Card>

        <div className="grid gap-3 lg:grid-cols-2">
          <Card title="Sign-up and access">
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold">Anyone can create an account</div>
                <div className="text-xs text-muted">When this is off, only an admin makes accounts, or people join with an invite link.</div>
              </div>
              <button
                className={`btn btn-sm ${data.settings.allow_signup ? "btn-bad" : "btn-primary"}`}
                disabled={busy === "signup"}
                onClick={() => act("signup", () => put("/api/settings", { allow_signup: !data.settings.allow_signup }), `Sign-up is now ${data.settings.allow_signup ? "off" : "on"}.`)}
              >
                {data.settings.allow_signup ? "Close sign-up" : "Open sign-up"}
              </button>
            </div>
            <div className="text-xs text-muted mt-3">Teams: {data.teams.map((team) => `${team.name} (${team.user_count ?? 0})`).join(", ")}</div>
            <div className="flex flex-wrap gap-2 mt-3 pt-3 border-t border-default">
              <span className="text-xs text-muted self-center">Export for a spreadsheet:</span>
              <a className="btn btn-sm" href="/api/admin/export/accounts.csv">Accounts CSV</a>
              <a className="btn btn-sm" href="/api/admin/export/runs.csv">Runs CSV</a>
            </div>
          </Card>

          <Card title="Recent failed runs" right={<span className="badge">{data.failed_runs.length}</span>}>
            {data.failed_runs.length === 0 && <div className="text-xs text-muted">No failed run.</div>}
            <div className="space-y-1 max-h-64 overflow-auto">
              {data.failed_runs.map((run) => (
                <div key={run.id} className="panel-2 border border-default rounded p-2">
                  <div className="text-xs font-semibold truncate">{run.request}</div>
                  <div className="text-[11px] text-bad truncate" title={run.error}>{run.error}</div>
                  <div className="text-[10px] text-muted">{run.updated_at} · project {run.project_id.slice(0, 8)}</div>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <Card title="Audit log" right={<span className="text-xs text-muted">last {data.recent_audit.length}</span>}>
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-xs">
              <thead className="text-muted text-left"><tr><th className="py-1">When</th><th>Who</th><th>What</th><th>Target</th><th>Code</th></tr></thead>
              <tbody>
                {data.recent_audit.map((row) => (
                  <tr key={row.id} className="border-t border-default">
                    <td className="py-1 pr-2 text-muted">{row.created_at}</td>
                    <td className="pr-2">{row.actor}</td>
                    <td className="pr-2 mono">{row.action}</td>
                    <td className="pr-2 truncate max-w-[220px]">{row.target || "—"}</td>
                    <td className={row.status >= 400 ? "text-bad" : ""}>{row.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

      </div>
    </div>
  );
}
