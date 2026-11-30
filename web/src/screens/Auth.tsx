import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, FlaskConical, MessageCircleHeart, Route } from "lucide-react";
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
    <div className="auth-split">
      <section className="auth-art" aria-label="About Lemeau">
      <div className="blob b1" aria-hidden /><div className="blob b2" aria-hidden /><div className="blob b3" aria-hidden />
      <svg className="lines" viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice" aria-hidden>
        <defs><linearGradient id="strokeG" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#C4BAF7" /><stop offset="1" stopColor="#7C6CF5" /></linearGradient></defs>
        <g className="motif m1" transform="translate(70 470) scale(8)"><path d="M3 5 C17 5 20 18 31 18 L43 18" /><path d="M3 31 C17 31 20 18 31 18 L43 18" /><circle cx="46.5" cy="18" r="2.2" /></g>
        <g className="motif m2" transform="translate(760 60) scale(8)"><path d="M3 5 C17 5 20 18 31 18 L43 18" /><path d="M3 31 C17 31 20 18 31 18 L43 18" /><circle cx="46.5" cy="18" r="2.2" /></g>
        <path id="pa" d="M-60 150 C 160 130, 270 330, 470 400" className="base" />
        <path d="M-60 150 C 160 130, 270 330, 470 400" className="flow" pathLength={1000} style={{ animationDelay: "0.0s", animationDuration: "6.0s" }} />
        <path id="pb" d="M-60 650 C 200 650, 300 500, 450 450" className="base" />
        <path d="M-60 650 C 200 650, 300 500, 450 450" className="flow" pathLength={1000} style={{ animationDelay: "1.3s", animationDuration: "7.5s" }} />
        <path id="pc" d="M1260 80 C 1040 120, 930 300, 760 400" className="base" />
        <path d="M1260 80 C 1040 120, 930 300, 760 400" className="flow" pathLength={1000} style={{ animationDelay: "2.6s", animationDuration: "9.0s" }} />
        <path id="pd" d="M1260 710 C 1030 700, 930 520, 770 430" className="base" />
        <path d="M1260 710 C 1030 700, 930 520, 770 430" className="flow" pathLength={1000} style={{ animationDelay: "3.9000000000000004s", animationDuration: "6.0s" }} />
        <path id="pe" d="M560 -40 C 640 110, 540 210, 600 340" className="base" />
        <path d="M560 -40 C 640 110, 540 210, 600 340" className="flow" pathLength={1000} style={{ animationDelay: "5.2s", animationDuration: "7.5s" }} />
        <path id="pf" d="M650 840 C 560 700, 660 640, 610 520" className="base" />
        <path d="M650 840 C 560 700, 660 640, 610 520" className="flow" pathLength={1000} style={{ animationDelay: "6.5s", animationDuration: "9.0s" }} />
        <circle cx="470" cy="400" r="6" fill="#6C5CF2" /><circle className="pulse" cx="470" cy="400" r="16" fill="#7C6CF5" />
        <circle cx="450" cy="450" r="4.5" fill="#8F84EE" /><circle className="pulse d2" cx="450" cy="450" r="12" fill="#8F84EE" />
        <circle cx="760" cy="400" r="6" fill="#6C5CF2" /><circle className="pulse d3" cx="760" cy="400" r="16" fill="#7C6CF5" />
        <circle cx="770" cy="430" r="4.5" fill="#8F84EE" /><circle className="pulse" cx="770" cy="430" r="12" fill="#8F84EE" />
        <circle cx="600" cy="340" r="4" fill="#A89CF2" /><circle cx="610" cy="520" r="4" fill="#A89CF2" /><circle cx="160" cy="215" r="4" fill="#A89CF2" /><circle cx="1010" cy="215" r="4" fill="#A89CF2" /><circle cx="230" cy="600" r="4" fill="#A89CF2" /><circle cx="990" cy="640" r="4" fill="#A89CF2" />
        <circle r="4.5" fill="#fff" stroke="#6C5CF2" strokeWidth="2"><animateMotion dur="8s" repeatCount="indefinite"><mpath href="#pa" /></animateMotion></circle>
        <circle r="4.5" fill="#fff" stroke="#6C5CF2" strokeWidth="2"><animateMotion dur="9s" begin="1.5s" repeatCount="indefinite"><mpath href="#pc" /></animateMotion></circle>
        <circle r="4.5" fill="#fff" stroke="#6C5CF2" strokeWidth="2"><animateMotion dur="10s" begin="3s" repeatCount="indefinite"><mpath href="#pb" /></animateMotion></circle>
        <circle r="4.5" fill="#fff" stroke="#6C5CF2" strokeWidth="2"><animateMotion dur="11s" begin="4.5s" repeatCount="indefinite"><mpath href="#pd" /></animateMotion></circle>
        <circle r="3.5" fill="#fff" stroke="#8F84EE" strokeWidth="2"><animateMotion dur="7s" begin="2s" repeatCount="indefinite"><mpath href="#pe" /></animateMotion></circle>
        <circle r="3.5" fill="#fff" stroke="#8F84EE" strokeWidth="2"><animateMotion dur="7s" begin="5s" repeatCount="indefinite"><mpath href="#pf" /></animateMotion></circle>
      </svg>
        <div className="art-copy">
          <Logo animated />
          <h2 className="art-h">A calmer way to run a more ambitious business.</h2>
          <ul className="art-points">
            <li><span><FlaskConical size={16} /></span><div><b>Rehearse before it goes live</b><small>See what a workflow would do. Nothing is sent.</small></div></li>
            <li><span><MessageCircleHeart size={16} /></span><div><b>Explained in your words</b><small>Your companion adjusts to how you like things explained.</small></div></li>
            <li><span><Route size={16} /></span><div><b>One place for every automation</b><small>Describe it in a sentence and check the steps.</small></div></li>
          </ul>
        </div>
        <div className="art-foot">Lemeau · 2026</div>
      </section>
      <div className="auth-form">
      <form className="auth-card" onSubmit={submit}>
        <div className="auth-head"><span className="m-logo"><Logo small /></span>
          <h1>{login ? "Welcome back" : "Create your workspace"}</h1>
          <div className="sub">{login ? "Sign in to your workspace" : "Everything stays on this computer"}</div></div>
        <div className="seg" role="tablist" aria-label="Sign in or create an account">
          <button type="button" role="tab" aria-selected={login} onClick={() => { setMode("login"); setError(""); }}>Sign in</button>
          <button type="button" role="tab" aria-selected={!login} onClick={() => { setMode("register"); setError(""); }}>Create account</button>
        </div>
        <div className="field"><label htmlFor="email">Email</label>
          <input id="email" type="email" autoComplete="email" required placeholder="you@company.com" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="pw">Password</label>
          <div className="pw"><input id="pw" type={show ? "text" : "password"} required minLength={login ? 1 : 10} autoComplete={login ? "current-password" : "new-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} />
            <button type="button" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}>{show ? <EyeOff size={16} /> : <Eye size={16} />}</button></div>
          {!login && <span className="hint">At least 10 characters. Three or four random words work well.</span>}</div>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="btn primary" disabled={busy}>{busy ? "One moment…" : <>{login ? "Continue" : "Create account"} <ArrowRight size={15} /></>}</button>
      </form>
      </div>
    </div>
  );
}
