import { useState } from "react";
import { LogOut, Palette, Send, Trash2 } from "lucide-react";
import { api, ApiError } from "../api";
import { SCALES, applyScale, getScale } from "../lib/scale";

export function Settings({ email, guest = false, onEdit, onLogout }: { email: string; guest?: boolean; onEdit: () => void; onLogout: () => void }) {
  const [size, setSize] = useState(getScale());
  const [msg, setMsg] = useState("");
  const [sent, setSent] = useState("");
  const [confirm, setConfirm] = useState("");
  const [err, setErr] = useState("");

  async function send() {
    setErr(""); setSent("");
    try { await api.feedback(msg, "settings"); setMsg(""); setSent("Thank you. I read every message."); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not send that. Is Lemeau running?"); }
  }
  async function wipe() {
    setErr("");
    try { await api.deleteMe(confirm); onLogout(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not delete. Is Lemeau running?"); }
  }
  return (
    <div><div className="page-h"><h1>Settings</h1></div>
      <div className="panel" style={{ display: "grid", gap: 16, maxWidth: 520 }}>
        <div><b style={{ color: "var(--ink)" }}>Account</b><div className="muted">{guest ? "Demo session (sample data)" : email}</div></div>
        <div><b style={{ color: "var(--ink)" }}>Interface size</b>
          <div style={{ display: "flex", gap: 6, marginTop: 6 }} role="radiogroup" aria-label="Interface size">
            {SCALES.map((s) => <button key={s.id} role="radio" aria-checked={size === s.id} aria-pressed={size === s.id} className="chip" onClick={() => { setSize(s.id); applyScale(s.id); }}>{s.label}</button>)}</div></div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {!guest && <button className="btn" onClick={onEdit}><Palette size={15} />Change companion</button>}
          <button className="btn" onClick={onLogout}><LogOut size={15} />{guest ? "Leave demo" : "Sign out"}</button></div>

        <div className="set-sec"><b style={{ color: "var(--ink)" }}>Tell me what to fix</b>
          <div className="muted">Something confusing, broken or missing? One sentence is enough.</div>
          <textarea className="set-ta" rows={3} maxLength={2000} value={msg} onChange={(e) => setMsg(e.target.value)} aria-label="Feedback" />
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button className="btn" disabled={msg.trim().length < 3} onClick={send}><Send size={15} />Send</button>
            {sent && <span className="muted" role="status">{sent}</span>}</div></div>

        <div className="set-sec"><b style={{ color: "var(--ink)" }}>Your data</b>
          <div className="muted">Read how Lemeau handles it: <a href="#privacy">Privacy</a> · <a href="#terms">Terms</a></div>
          <div className="muted" style={{ marginTop: 8 }}>Delete everything Lemeau holds about you: your account, workflows, runs, connections and messages. This cannot be undone.</div>
          <div style={{ display: "flex", gap: 8, marginTop: 6, flexWrap: "wrap" }}>
            <input className="set-in" placeholder='Type "delete my data"' value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-label="Type delete my data to confirm" />
            <button className="btn danger" disabled={confirm.trim().toLowerCase() !== "delete my data"} onClick={wipe}><Trash2 size={15} />Delete my data</button></div></div>
        {err && <p className="error" role="alert">{err}</p>}
      </div></div>);
}
