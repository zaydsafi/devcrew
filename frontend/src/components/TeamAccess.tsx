import { useEffect, useState } from "react";
import { del, get, post, timeAgo } from "../api";
import { Card, Field, Notice } from "./ui";

type KeyRow = {
  id: string; name: string; prefix: string; team_id: string; username?: string;
  created_at: string; last_used_at: string; token?: string;
};
type SessionRow = { id: string; created_at: string; expires_at: string; user_agent: string; ip: string; current: boolean };
type TeamRow = { id: string; name: string; plan?: string };
type InviteRow = {
  id: string; team_id: string; role: string; prefix: string; created_by: string;
  created_at: string; expires_at: string; used_at: string; usable: boolean;
};

type Props = { isAdmin: boolean; local?: boolean };

export default function TeamAccess({ isAdmin, local }: Props) {
  const [keys, setKeys] = useState<KeyRow[]>([]);
  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [teams, setTeams] = useState<TeamRow[]>([]);
  const [invites, setInvites] = useState<InviteRow[]>([]);
  const [keyName, setKeyName] = useState("");
  const [newToken, setNewToken] = useState("");
  const [inviteTeam, setInviteTeam] = useState("default");
  const [inviteRole, setInviteRole] = useState("member");
  const [inviteLink, setInviteLink] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function load() {
    if (local) return;
    try {
      const [keyRows, sessionRows, teamRows] = await Promise.all([
        get<KeyRow[]>("/api/keys"),
        get<SessionRow[]>("/api/auth/sessions"),
        get<TeamRow[]>("/api/teams"),
      ]);
      setKeys(keyRows);
      setSessions(sessionRows);
      setTeams(teamRows);
      if (!teamRows.some((team) => team.id === inviteTeam) && teamRows[0]) setInviteTeam(teamRows[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function loadInvites(teamId: string) {
    if (local || !teamId) return;
    try {
      setInvites(await get<InviteRow[]>(`/api/teams/${teamId}/invites`));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [local]);

  useEffect(() => {
    void loadInvites(inviteTeam);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inviteTeam, local]);

  async function createKey() {
    setBusy("key");
    setError("");
    setMessage("");
    try {
      const row = await post<KeyRow>("/api/keys", { name: keyName.trim() });
      setNewToken(row.token || "");
      setKeyName("");
      await load();
      setMessage("Key made. Copy it now. The app does not show it again.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function revokeKey(id: string) {
    setBusy(id);
    try {
      await del(`/api/keys/${id}`);
      await load();
      setMessage("Key deleted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function revokeSession(id: string) {
    setBusy(id);
    try {
      await del(`/api/auth/sessions/${id}`);
      await load();
      setMessage("Device signed out.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function revokeOthers() {
    setBusy("others");
    try {
      const result = await post<{ removed: number }>("/api/auth/sessions/revoke-others", {});
      await load();
      setMessage(`${result.removed} other device(s) signed out.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function createInvite() {
    setBusy("invite");
    setError("");
    try {
      const row = await post<{ token: string }>(`/api/teams/${inviteTeam}/invites`, { role: inviteRole });
      setInviteLink(`${window.location.origin}/?invite=${encodeURIComponent(row.token)}`);
      await loadInvites(inviteTeam);
      setMessage("Invite ready. Send the link to one person. It works one time.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function revokeInvite(id: string) {
    setBusy(id);
    try {
      await del(`/api/invites/${id}`);
      await loadInvites(inviteTeam);
      setMessage("Invite removed.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  }

  async function copy(text: string, label: string) {
    try {
      await navigator.clipboard.writeText(text);
      setMessage(`${label} copied.`);
    } catch {
      setError("The browser did not let the app copy. Select the text and copy it by hand.");
    }
  }

  return (
    <Card title="Team access: API keys, devices and invites">
      <p className="text-xs text-muted mb-2">
        An API key lets a script or the command-line tool act as your account. An invite adds one person to a team.
        A session is one browser or device that is logged in.
      </p>
      {local && <Notice>Make an account first. The local user has no keys, sessions or invites.</Notice>}
      {message && <div className="text-xs text-ok mb-2">{message}</div>}
      {error && <div className="text-xs text-bad mb-2">{error}</div>}

      {!local && (
        <>
          <div className="border-t border-default pt-3 mt-1">
            <div className="text-xs font-semibold mb-2">API keys</div>
            <div className="flex flex-wrap gap-2 mb-2">
              <input
                className="input flex-1 min-w-[180px]"
                placeholder="Key name, e.g. laptop CLI"
                value={keyName}
                onChange={(event) => setKeyName(event.target.value)}
              />
              <button className="btn btn-sm btn-primary" disabled={!keyName.trim() || busy === "key"} onClick={createKey}>
                Create key
              </button>
            </div>
            {newToken && (
              <div className="panel-2 border border-default rounded-lg p-2 mb-2">
                <div className="text-[11px] font-semibold mb-1">New key (shown once)</div>
                <div className="flex flex-wrap items-center gap-2">
                  <code className="text-[11px] mono break-all flex-1">{newToken}</code>
                  <button className="btn btn-sm" onClick={() => copy(newToken, "Key")}>Copy</button>
                  <button className="btn btn-sm" onClick={() => setNewToken("")}>Hide</button>
                </div>
              </div>
            )}
            {keys.length === 0 && <div className="text-xs text-muted mb-2">No keys yet.</div>}
            {keys.map((row) => (
              <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-2">
                <span className="font-semibold">{row.name}</span>
                <span className="mono text-muted">{row.prefix}…</span>
                {isAdmin && row.username && <span className="badge">{row.username}</span>}
                <span className="text-muted ml-auto">
                  {row.last_used_at ? `used ${timeAgo(row.last_used_at)}` : "never used"}
                </span>
                <button className="btn btn-sm btn-bad" disabled={busy === row.id} onClick={() => revokeKey(row.id)}>Delete</button>
              </div>
            ))}
          </div>

          <div className="border-t border-default pt-3 mt-3">
            <div className="flex items-center gap-2 mb-2">
              <div className="text-xs font-semibold">Open sessions</div>
              <button className="btn btn-sm ml-auto" disabled={busy === "others"} onClick={revokeOthers}>
                Sign out other devices
              </button>
            </div>
            {sessions.map((row) => (
              <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-2">
                <span className={`badge ${row.current ? "text-ok" : ""}`}>{row.current ? "this device" : "other"}</span>
                <span className="truncate max-w-[220px]" title={row.user_agent}>{row.user_agent || "unknown browser"}</span>
                {row.ip && <span className="text-muted mono">{row.ip}</span>}
                <span className="text-muted ml-auto">started {timeAgo(row.created_at)}</span>
                {!row.current && (
                  <button className="btn btn-sm" disabled={busy === row.id} onClick={() => revokeSession(row.id)}>Sign out</button>
                )}
              </div>
            ))}
          </div>

          <div className="border-t border-default pt-3 mt-3">
            <div className="text-xs font-semibold mb-2">Invite a person</div>
            <div className="grid gap-2 sm:grid-cols-[1fr_120px_auto] items-end mb-2">
              <Field label="Team">
                <select className="input" value={inviteTeam} onChange={(event) => setInviteTeam(event.target.value)}>
                  {teams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                </select>
              </Field>
              <Field label="Role">
                <select className="input" value={inviteRole} onChange={(event) => setInviteRole(event.target.value)}>
                  <option value="member">member</option>
                  <option value="viewer">viewer</option>
                </select>
              </Field>
              <button className="btn btn-sm btn-primary mb-3" disabled={busy === "invite"} onClick={createInvite}>Make invite</button>
            </div>
            {inviteLink && (
              <div className="panel-2 border border-default rounded-lg p-2 mb-2">
                <div className="text-[11px] font-semibold mb-1">Invite link (works one time)</div>
                <div className="flex flex-wrap items-center gap-2">
                  <code className="text-[11px] mono break-all flex-1">{inviteLink}</code>
                  <button className="btn btn-sm" onClick={() => copy(inviteLink, "Link")}>Copy</button>
                </div>
              </div>
            )}
            {invites.length === 0 && <div className="text-xs text-muted">No invites for this team yet.</div>}
            {invites.map((row) => (
              <div key={row.id} className="flex flex-wrap items-center gap-2 text-xs border-t border-default py-2">
                <span className={`badge ${row.usable ? "text-ok" : "text-muted"}`}>{row.usable ? "open" : row.used_at ? "used" : "expired"}</span>
                <span className="mono text-muted">{row.prefix}…</span>
                <span className="text-muted">{row.role}</span>
                <span className="text-muted ml-auto">{row.used_at ? `used ${timeAgo(row.used_at)}` : `ends ${row.expires_at.slice(0, 10)}`}</span>
                <button className="btn btn-sm btn-bad" disabled={busy === row.id} onClick={() => revokeInvite(row.id)}>Remove</button>
              </div>
            ))}
          </div>
        </>
      )}
    </Card>
  );
}
