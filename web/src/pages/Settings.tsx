import { Palette, LogOut } from "lucide-react";

export function Settings({ email, onEdit, onLogout }: { email: string; onEdit: () => void; onLogout: () => void }) {
  return (
    <div><div className="page-h"><h1>Settings</h1></div>
      <div className="panel" style={{ display: "grid", gap: 12, maxWidth: 520 }}>
        <div><b style={{ color: "var(--ink)" }}>Account</b><div className="muted">{email}</div></div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="btn" onClick={onEdit}><Palette size={15} />Change companion</button>
          <button className="btn" onClick={onLogout}><LogOut size={15} />Sign out</button></div>
      </div></div>);
}
