import { useEffect, useRef, useState } from "react";
import { Bell, GitBranch, LayoutDashboard, LayoutTemplate, LogOut, PlayCircle, Plug, Search } from "lucide-react";
import { CompanionPanel } from "../components/CompanionPanel";
import { Connections } from "../pages/Connections";
import { Dashboard } from "../pages/Dashboard";
import { Runs } from "../pages/Runs";
import { Workflows } from "../pages/Workflows";
import type { Companion, ProfileResponse } from "../types";

const NAV = [
  { id: "dashboard", label: "Dashboard", Icon: LayoutDashboard },
  { id: "workflows", label: "Workflows", Icon: GitBranch },
  { id: "runs", label: "Runs", Icon: PlayCircle },
  { id: "connections", label: "Connections", Icon: Plug },
  { id: "templates", label: "Templates", Icon: LayoutTemplate },
] as const;
type Page = (typeof NAV)[number]["id"];

export function Shell({ email, companion, profile, onEdit, onProfile, onLogout }: {
  email: string; companion: Companion; profile: ProfileResponse;
  onEdit: () => void; onProfile: (p: ProfileResponse) => void; onLogout: () => void;
}) {
  const [page, setPage] = useState<Page>("dashboard");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); input.current?.focus(); } };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, []);
  const who = profile.profile.preferred_name ?? email.split("@")[0];
  const label = NAV.find((n) => n.id === page)!.label;

  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Main">
        <div className="wordmark">Lemeau<span className="dot">.</span></div>
        {NAV.map(({ id, label: l, Icon }) => (
          <button key={id} className="nav-item" aria-current={page === id ? "page" : undefined} onClick={() => setPage(id)}><Icon size={18} />{l}</button>))}
        <div className="userrow">
          <div className="initials" aria-hidden>{who.slice(0, 1).toUpperCase()}</div>
          <div className="who"><b>{who}</b><span>{email}</span></div>
          <button className="menu-btn" aria-label="Sign out" onClick={onLogout}><LogOut size={16} /></button>
        </div>
      </nav>
      <div className="workspace">
        <header className="topbar">
          <div className="crumbs"><span>Lemeau</span><span>/</span><b>{label}</b></div>
          <label className="search"><Search size={16} /><span className="sr-only">Ask {companion.name}</span>
            <input ref={input} placeholder={`Ask ${companion.name}…`} style={{ border: 0, background: "none", outline: "none", flex: 1 }}
              onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} /><kbd>⌘K</kbd></label>
          <button className="bell" aria-label="Notifications"><Bell size={18} /></button>
        </header>
        <main className="main" id="main">
          {page === "dashboard" && <Dashboard name={who} go={(p) => setPage(p as Page)} />}
          {page === "workflows" && <Workflows />}
          {page === "runs" && <Runs />}
          {page === "connections" && <Connections />}
          {page === "templates" && <div className="panel"><h2 className="display" style={{ fontSize: 28 }}>Templates</h2><p className="muted">Ready-made workflows arrive in Phase 3, together with the canvas.</p></div>}
        </main>
        <CompanionPanel companion={companion} profile={profile} onProfile={onProfile} onEdit={onEdit} inputRef={input} />
      </div>
    </div>
  );
}
