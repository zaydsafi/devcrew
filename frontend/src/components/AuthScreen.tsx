import { useState } from "react";
import { post } from "../api";
import { IconByName } from "./Icons";

export type AuthStatus = {
  auth_required: boolean;
  has_users: boolean;
  login_required: boolean;
  user: { id: string; username: string; role: string; local?: boolean } | null;
  google_configured?: boolean;
  signup_enabled?: boolean;
};

type Props = {
  status: AuthStatus;
  onAuthed: () => void | Promise<void>;
};

export default function AuthScreen({ status, onAuthed }: Props) {
  const setup = !status.has_users;
  const canSignUp = !setup && Boolean(status.signup_enabled);
  const inviteFromUrl = new URLSearchParams(window.location.search).get("invite") || "";
  const [mode, setMode] = useState<"login" | "signup" | "join">(inviteFromUrl ? "join" : "login");
  const [invite, setInvite] = useState(inviteFromUrl);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = setup || (mode === "signup" && canSignUp);
  const joining = !setup && mode === "join";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (signup && password !== confirm) {
      setError("The two passwords are different.");
      return;
    }
    setBusy(true);
    try {
      if (setup) {
        await post("/api/auth/setup", { username: username.trim(), password });
      } else if (joining) {
        await post("/api/auth/join", { token: invite.trim(), username: username.trim(), password });
      } else if (signup) {
        await post("/api/auth/signup", { username: username.trim(), password });
      } else {
        await post("/api/auth/login", { username: username.trim(), password });
      }
      // The invite code has been used. Keep it out of the address bar and the history.
      if (joining) window.history.replaceState({}, "", window.location.pathname);
      await onAuthed();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="h-full flex items-center justify-center p-6">
      <form onSubmit={submit} className="card p-6 w-full max-w-sm space-y-4">
        <div className="flex flex-col items-center text-center gap-2">
          <span className="fb-brand-mark" style={{ width: 40, height: 40, borderRadius: 12 }}>
            <IconByName name="sparkles" size={20} />
          </span>
          <div className="font-bold text-lg">DevCrew</div>
          <div className="text-xs text-muted">
            {setup
              ? "Create the first admin account for this DevCrew server."
              : joining
                ? "Join a team with your invite code."
                : signup
                  ? "Make a free account. You get a 14-day Pro trial, then your own Free team."
                  : "Log in to your DevCrew account."}
          </div>
        </div>
        {canSignUp && (
          <div className="grid grid-cols-3 gap-1 panel-2 border border-default rounded-lg p-1">
            <button
              type="button"
              className={`btn btn-sm ${mode === "login" ? "btn-primary" : ""}`}
              onClick={() => { setMode("login"); setError(""); }}
            >
              Log in
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === "signup" ? "btn-primary" : ""}`}
              onClick={() => { setMode("signup"); setError(""); }}
            >
              Create account
            </button>
            <button
              type="button"
              className={`btn btn-sm ${mode === "join" ? "btn-primary" : ""}`}
              onClick={() => { setMode("join"); setError(""); }}
            >
              Invite code
            </button>
          </div>
        )}
        {joining && (
          <label className="block">
            <div className="text-xs font-semibold mb-1">Invite code</div>
            <input className="input mono" value={invite} onChange={(e) => setInvite(e.target.value)} placeholder="Paste the code from your invite link" required />
            <div className="text-[11px] text-muted mt-1">An invite works one time and ends after 7 days.</div>
          </label>
        )}
        {error && <div className="text-xs text-bad" role="alert">{error}</div>}
        <label className="block">
          <div className="text-xs font-semibold mb-1">User name</div>
          <input className="input" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus required minLength={2} />
        </label>
        <label className="block">
          <div className="text-xs font-semibold mb-1">Password</div>
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={signup || joining ? "new-password" : "current-password"} required minLength={signup || joining ? 8 : 1} />
          {(signup || joining) && <div className="text-[11px] text-muted mt-1">At least 8 characters.</div>}
        </label>
        {signup && (
          <label className="block">
            <div className="text-xs font-semibold mb-1">Repeat password</div>
            <input className="input" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required minLength={8} />
          </label>
        )}
        <button className="btn btn-primary w-full" type="submit" disabled={busy}>
          {busy ? "Please wait…" : setup ? "Create admin account" : joining ? "Join the team" : signup ? "Create free account" : "Log in"}
        </button>
        {signup && !setup && (
          <div className="text-[11px] text-muted text-center">
            The Pro trial gives 15 projects, 10 members, 500 runs and 5,000,000 tokens for 14 days. After that the Free plan applies.
          </div>
        )}
        {!signup && status.google_configured ? (
          <button
            type="button"
            className="btn w-full"
            onClick={async () => {
              try {
                const data = await (await fetch("/api/auth/google/start")).json();
                if (data.url) window.location.href = data.url;
              } catch (err) {
                setError(err instanceof Error ? err.message : String(err));
              }
            }}
          >
            Sign in with Google
          </button>
        ) : !signup ? (
          <div className="text-[11px] text-muted text-center">
            Google sign-in is not set up. An admin can enable it by setting GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET and GOOGLE_REDIRECT_URI.
          </div>
        ) : null}
      </form>
    </div>
  );
}
