import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, errorText } from "../lib/api.js";
import { Button, Table } from "./ui.jsx";

const AuthContext = createContext({ user: null, enabled: false, setupNeeded: false, refresh() {}, signOut() {} });
export const useAuth = () => useContext(AuthContext);

/** Shows the sign-in screen when accounts exist and nobody is signed in; otherwise renders the app. */
export function AuthGate({ children }) {
  const [state, setState] = useState(null);
  const refresh = useCallback(() => api("/api/auth/me").then(setState, () => setState({ auth_enabled: false, setup_needed: false, user: null })), []);
  useEffect(() => { refresh(); addEventListener("auth-expired", refresh); return () => removeEventListener("auth-expired", refresh); }, [refresh]);
  if (!state) return <p className="muted" style={{ padding: 32 }}>Loading</p>;
  if (state.auth_enabled && !state.user) return <Login onDone={refresh} />;
  const signOut = async () => { await api("/api/auth/logout", { method: "POST", body: {} }); refresh(); };
  return <AuthContext.Provider value={{ user: state.user, enabled: state.auth_enabled, setupNeeded: state.setup_needed, refresh, signOut }}>
    {children}</AuthContext.Provider>;
}

function Field({ label, ...props }) {
  return <label>{label}<input {...props} /></label>;
}

function Login({ onDone }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    try { await api("/api/auth/login", { method: "POST", body: { username, password } }); onDone(); }
    catch (err) { setError(errorText(err)); setPassword(""); }
  };
  return (
    <main className="signin">
      <form onSubmit={submit} aria-labelledby="signin-title">
        <b className="wordmark">REALITYSIM</b>
        <h1 id="signin-title">Sign in</h1>
        <Field label="Username" autoComplete="username" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} />
        <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p role="alert" className="bad">{error}</p>}
        <Button type="submit" className="primary block" disabled={!username || !password}>Sign in</Button>
        <p className="muted small">Accounts are stored on this machine. Ask an admin if you need one.</p>
      </form>
    </main>
  );
}

const ROLE_HELP = "Viewer: read only. Analyst: can also run experiments and design models. Admin: can also manage accounts and see the audit history.";

/** First-time setup (creates the admin and turns sign-in on), then account management for admins. */
export function Accounts({ onError }) {
  const { setupNeeded, user, refresh } = useAuth();
  const [users, setUsers] = useState(null);
  const [form, setForm] = useState({ username: "", password: "", role: "analyst" });
  const load = useCallback(() => api("/api/users").then(setUsers, (e) => onError(errorText(e))), [onError]);
  useEffect(() => { if (!setupNeeded) load(); }, [setupNeeded, load]);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const run = (fn) => async (e) => { e?.preventDefault(); try { await fn(); } catch (err) { onError(errorText(err)); } };

  if (setupNeeded) return (
    <main className="page narrow">
      <h1>Protect this instance</h1>
      <p className="muted">Nobody has to sign in yet. Create the first account to require a username and password from everyone. It becomes the admin.</p>
      <form onSubmit={run(async () => { await api("/api/auth/setup", { method: "POST", body: { username: form.username, password: form.password } });
        setForm({ username: "", password: "", role: "analyst" }); // never carry the new password into the next form
        refresh(); })}>
        <Field label="Username" autoComplete="username" value={form.username} onChange={set("username")} />
        <Field label="Password (at least 10 characters)" type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />
        <Button type="submit" className="primary" disabled={!form.username || form.password.length < 10}>Create admin account and require sign-in</Button>
      </form>
    </main>);

  return (
    <main className="page">
      <h1>Accounts</h1>
      <p className="muted">{ROLE_HELP}</p>
      {!users ? <p className="muted">Loading</p> : <Table head={["Username", "Role", "Status", ""]} rows={users.map((u) => [u.username,
        <select aria-label={`Role of ${u.username}`} className="auto" value={u.role}
          onChange={run(async (e) => { await api(`/api/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }); load(); })}>
          {["viewer", "analyst", "admin"].map((r) => <option key={r}>{r}</option>)}</select>,
        u.disabled ? "Disabled" : u.username === user?.username ? "Active (you)" : "Active",
        <Button onClick={run(async () => { await api(`/api/users/${u.id}`, { method: "PATCH", body: { disabled: !u.disabled } }); load(); })}>
          {u.disabled ? "Enable" : "Disable"}</Button>])} />}
      <h2>Add an account</h2>
      <form className="grid" onSubmit={run(async () => { await api("/api/users", { method: "POST", body: form }); setForm({ username: "", password: "", role: "analyst" }); load(); })}>
        <Field label="Username" autoComplete="off" value={form.username} onChange={set("username")} />
        <Field label="Initial password (10+ characters)" type="password" autoComplete="new-password" value={form.password} onChange={set("password")} />
        <label>Role<select value={form.role} onChange={set("role")}>{["viewer", "analyst", "admin"].map((r) => <option key={r}>{r}</option>)}</select></label>
        <Button type="submit" className="primary" disabled={!form.username || form.password.length < 10}>Add account</Button>
      </form>
    </main>
  );
}

/** Change your own password. Your other sessions end; this one carries on. */
export function MyAccount({ onError }) {
  const { user } = useAuth();
  const [form, setForm] = useState({ current: "", new: "", again: "" });
  const [done, setDone] = useState(false);
  const set = (k) => (e) => { setDone(false); setForm({ ...form, [k]: e.target.value }); };
  const mismatch = form.again !== "" && form.new !== form.again;
  const submit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/auth/password", { method: "POST", body: { current: form.current, new: form.new } });
      setForm({ current: "", new: "", again: "" });
      setDone(true);
    } catch (err) { onError(errorText(err)); setForm({ ...form, current: "" }); }
  };
  return (
    <main className="page narrow">
      <h1>My account</h1>
      <p className="muted">Signed in as <b>{user?.username}</b> ({user?.role}).</p>
      <h2>Change password</h2>
      <form onSubmit={submit}>
        <Field label="Current password" type="password" autoComplete="current-password" value={form.current} onChange={set("current")} />
        <Field label="New password (at least 10 characters)" type="password" autoComplete="new-password" value={form.new} onChange={set("new")} />
        <Field label="New password again" type="password" autoComplete="new-password" value={form.again} onChange={set("again")} />
        {mismatch && <p role="alert" className="bad">The two new passwords do not match.</p>}
        {done && <p role="status" className="good">Password changed. Your other sessions have been signed out.</p>}
        <Button type="submit" className="primary" disabled={!form.current || form.new.length < 10 || form.new !== form.again}>Change password</Button>
      </form>
    </main>
  );
}
