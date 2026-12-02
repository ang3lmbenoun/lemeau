import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, Play } from "lucide-react";
import { api, ApiError } from "../api";
import { Logo } from "../components/Logo";

const KEY = "lemeau.email";
const read = () => { try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; } };
const save = (v: string | null) => { try { v ? localStorage.setItem(KEY, v) : localStorage.removeItem(KEY); } catch { /* private mode */ } };

/** Soft waves and curves. Light travels along the curves, small handwritten words mark what is happening. */
function Backdrop() {
  return (
    <div className="lg-bg" aria-hidden>
      <div className="lg-blob a" /><div className="lg-blob b" /><div className="lg-blob c" />
      <svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="lgw" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#E4DDF6" stopOpacity=".7" /><stop offset="1" stopColor="#C9BFF3" stopOpacity=".55" /></linearGradient>
          <linearGradient id="lgl" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#B7AEF5" /><stop offset="1" stopColor="#7C6CF5" /></linearGradient>
        </defs>
        <path className="wave w1" d="M-40 640 C 120 600, 250 700, 380 780 L 380 900 L -40 900 Z" fill="url(#lgw)" />
        <path className="wave w2" d="M1440 660 C 1330 640, 1250 730, 1190 900 L1440 900 Z" fill="url(#lgw)" />
        <path d="M-20 160 C 200 180, 330 300, 520 470" className="curve" stroke="url(#lgl)" />
        <path d="M1000 -20 C 1100 120, 1180 220, 1180 420 S 1120 700, 1090 900" className="curve slow" stroke="url(#lgl)" />
        <path id="lgr1" d="M-20 160 C 200 180, 330 300, 520 470" fill="none" />
        <circle r="5" className="dot"><animateMotion dur="11s" repeatCount="indefinite"><mpath href="#lgr1" /></animateMotion></circle>
      </svg>
    </div>
  );
}

export function Auth({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState(read);
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [remember, setRemember] = useState(() => read() !== "");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState(false);
  useEffect(() => { api.authConfig().then((c) => setDemo(!!c.demo)).catch(() => undefined); }, []);

  async function tryDemo() {
    setBusy(true); setError(""); setNote("");
    try { await api.guest(); onDone(); }
    catch (err) { setError(err instanceof ApiError ? err.message : "Could not reach Lemeau. Is it running?"); }
    finally { setBusy(false); }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(""); setNote("");
    try {
      await (mode === "login" ? api.login(email, password) : api.register(email, password));
      save(remember ? email : null);
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach Lemeau. Is it running?");
    } finally { setBusy(false); }
  }
  const login = mode === "login";
  return (
    <div className="lg-page">
      <Backdrop />
      <form className="lg-card" onSubmit={submit}>
        <div className="lg-logo"><Logo small animated /></div>
        <h1>{login ? "Welcome back" : "Create your workspace"}</h1>
        <div className="lg-sub">{login ? "Sign in to your workspace" : "Everything stays on this computer"}</div>
        <div className="field"><label htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="email" required placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="pw">Password</label>
          <div className="pw"><input id="pw" type={show ? "text" : "password"} required minLength={login ? 1 : 10} autoComplete={login ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="button" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button></div>
          {!login && <span className="hint">At least 10 characters. Three or four random words work well.</span>}</div>
        <div className="lg-row">
          <label className="lg-check"><input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />Remember me</label>
          <button type="button" className="lg-link" onClick={() => { setError(""); setNote("Password reset is not available yet."); }}>Forgot password?</button>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {note && <p className="lg-note" role="status">{note}</p>}
        <button className="btn primary lg-go" disabled={busy}>{busy ? "One moment…" : <>{login ? "Continue" : "Create account"} <ArrowRight size={15} /></>}</button>
        <div className="lg-or"><span>OR</span></div>
        <button type="button" className="lg-google" onClick={() => { setError(""); setNote("Google sign-in is not available yet."); }}>
          <svg width="17" height="17" viewBox="0 0 48 48" aria-hidden><path fill="#4285F4" d="M45 24.5c0-1.6-.1-3.1-.4-4.5H24v8.5h11.8c-.5 2.8-2.1 5.1-4.4 6.7v5.5h7.1c4.2-3.8 6.5-9.5 6.5-16.2z" /><path fill="#34A853" d="M24 46c5.9 0 10.9-2 14.5-5.3l-7.1-5.5c-2 1.3-4.5 2.1-7.4 2.1-5.7 0-10.5-3.8-12.2-9H4.5v5.7C8.1 41.1 15.5 46 24 46z" /><path fill="#FBBC05" d="M11.8 28.3c-.4-1.3-.7-2.7-.7-4.3s.3-2.9.7-4.3v-5.7H4.5C3 17 2 20.400 2 24s1 7 2.500 10l7.300-5.700z" /><path fill="#EA4335" d="M24 10.700c3.200 0 6.100 1.100 8.400 3.300l6.300-6.300C34.900 4.100 29.900 2 24 2 15.500 2 8.100 6.900 4.500 14l7.300 5.700c1.700-5.200 6.500-9 12.200-9z" /></svg>
          Continue with Google</button>
        {demo && (<>
          <button type="button" className="lg-demo" disabled={busy} onClick={tryDemo}><Play size={14} />Try the demo, no sign-up</button>
          <div className="lg-demo-hint">Sample emails, nothing is sent. The first load can take a minute.</div></>)}
        <div className="lg-switch">{login ? "New here?" : "Already have an account?"} <button type="button" className="lg-link" onClick={() => { setMode(login ? "register" : "login"); setError(""); setNote(""); }}>{login ? "Create an account" : "Sign in"}</button></div>
      </form>
      <div className="lg-legal"><a href="#privacy">Privacy</a> · <a href="#terms">Terms</a></div>
    </div>
  );
}
