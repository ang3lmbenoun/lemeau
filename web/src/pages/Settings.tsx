import { useState } from "react";
import { LogOut, Palette } from "lucide-react";
import { SCALES, applyScale, getScale } from "../lib/scale";

export function Settings({ email, onEdit, onLogout }: { email: string; onEdit: () => void; onLogout: () => void }) {
  const [size, setSize] = useState(getScale());
  return (
    <div><div className="page-h"><h1>Settings</h1></div>
      <div className="panel" style={{ display: "grid", gap: 16, maxWidth: 520 }}>
        <div><b style={{ color: "var(--ink)" }}>Account</b><div className="muted">{email}</div></div>
        <div><b style={{ color: "var(--ink)" }}>Interface size</b>
          <div style={{ display: "flex", gap: 6, marginTop: 6 }} role="radiogroup" aria-label="Interface size">
            {SCALES.map((s) => <button key={s.id} role="radio" aria-checked={size === s.id} aria-pressed={size === s.id} className="chip" onClick={() => { setSize(s.id); applyScale(s.id); }}>{s.label}</button>)}</div></div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn" onClick={onEdit}><Palette size={15} />Change companion</button>
          <button className="btn" onClick={onLogout}><LogOut size={15} />Sign out</button></div>
      </div></div>);
}
