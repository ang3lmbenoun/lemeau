import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { api, ApiError } from "../api";
import { Logo } from "../components/Logo";

export function Auth({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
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
  const login = mode === "login";
  return (
    <div className="auth-bg">
      <svg className="lines" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" aria-hidden>
        <path d="M-20 160 C 200 150, 330 330, 520 420" fill="none" stroke="#B9AEF2" strokeWidth="1" opacity=".7" />
        <path d="M1220 20 C 1030 220, 900 380, 930 760" fill="none" stroke="#B9AEF2" strokeWidth="1" opacity=".7" />
        <line x1="250" y1="0" x2="250" y2="560" stroke="#D5CFE6" strokeDasharray="3 5" />
        <circle cx="250" cy="290" r="7" fill="#7C6CF5" /><circle cx="250" cy="290" r="16" fill="#7C6CF5" opacity=".15" />
        <circle cx="250" cy="480" r="4" fill="#A89CF2" /><circle cx="1010" cy="205" r="4" fill="#A89CF2" /><circle cx="885" cy="545" r="4" fill="#A89CF2" /><circle cx="955" cy="700" r="5" fill="#8F84EE" />
      </svg>
      <form className="auth-card" onSubmit={submit}>
        <div className="center"><Logo />
          <h1 className="display" style={{ fontFamily: "var(--font-ui)" }}>{login ? "Welcome back" : "Create your workspace"}</h1>
          <div className="sub">{login ? "Sign in to your workspace" : "Everything stays on this computer"}</div></div>
        <div className="field"><label htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="email" required placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="pw">Password</label>
          <div className="pw"><input id="pw" type={show ? "text" : "password"} required minLength={login ? 1 : 10} autoComplete={login ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="button" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button></div>
          {!login && <span className="hint">At least 10 characters. Three or four random words work well.</span>}</div>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary" disabled={busy}>{busy ? "One moment…" : <>{login ? "Continue" : "Create account"} <ArrowRight size={15} /></>}</button>
        <div className="auth-switch">{login ? "New here? " : "Already have an account? "}
          <button type="button" className="btn link" onClick={() => { setMode(login ? "register" : "login"); setError(""); }}>{login ? "Create an account" : "Sign in"}</button></div>
      </form>
    </div>
  );
}
