import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";

export function Auth({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await (mode === "login" ? api.login(email, password) : api.register(email, password));
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach Lemeau. Is it running?");
    } finally { setBusy(false); }
  }

  return (
    <div className="center-page">
      <form className="card auth-card" onSubmit={submit}>
        <div className="wordmark">Lemeau<span className="dot">.</span></div>
        <p className="muted" style={{ marginTop: 6 }}>Your automation companion. Everything stays on this computer.</p>
        <div className="tabs-inline" role="tablist">
          <button type="button" role="tab" aria-pressed={mode === "login"} className="chip" onClick={() => setMode("login")}>Sign in</button>
          <button type="button" role="tab" aria-pressed={mode === "register"} className="chip" onClick={() => setMode("register")}>Create account</button>
        </div>
        <div className="field"><label htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="pw">Password</label>
          <input id="pw" type="password" required minLength={mode === "register" ? 10 : 1} autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
          {mode === "register" && <span className="hint">At least 10 characters. Three or four random words work well.</span>}</div>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary" disabled={busy} style={{ width: "100%", justifyContent: "center" }}>
          {busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
    </div>
  );
}
