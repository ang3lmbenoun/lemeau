import { useEffect, useRef, useState } from "react";
import { AlertTriangle, BookOpen, ChevronRight, CircleAlert, Clock, Cog, FileText, GitBranch, LayoutGrid, LogOut, Plug, Plus, Search, Settings as Gear, Sparkles, Workflow } from "lucide-react";
import { CompanionPanel } from "../components/CompanionPanel";
import { Logo } from "../components/Logo";
import { Nudge } from "../components/Nudge";
import { Notifications } from "../components/Notifications";
import { portraitUrl } from "../portraits";
import { needsAttention, useData } from "../lib/data";
import { Build } from "../pages/Build";
import { Automations } from "../pages/Automations";
import { Connections } from "../pages/Connections";
import { Operations } from "../pages/Operations";
import { Overview } from "../pages/Overview";
import { Settings } from "../pages/Settings";
import { Soon } from "../pages/Soon";
import { WorkflowView } from "../pages/WorkflowView";
import { Workspace } from "../pages/Workspace";
import type { Companion, ProfileResponse } from "../types";

const NAV = [
  { id: "overview", label: "Overview", Icon: LayoutGrid },
  { id: "build", label: "Build", Icon: Sparkles },
  { id: "automations", label: "Automations", Icon: Workflow },
  { id: "knowledge", label: "Knowledge", Icon: BookOpen },
  { id: "operations", label: "Operations", Icon: Clock },
  { id: "connections", label: "Connections", Icon: Plug },
  { id: "templates", label: "Templates", Icon: FileText },
  { id: "settings", label: "Settings", Icon: Gear },
] as const;
type Page = (typeof NAV)[number]["id"];

const read = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const write = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

export function Shell({ email, guest = null, companion, profile, onEdit, onProfile, onLogout }: {
  email: string; guest?: { expires: string | null } | null; companion: Companion; profile: ProfileResponse;
  onEdit: () => void; onProfile: (p: ProfileResponse) => void; onLogout: () => void;
}) {
  const [page, setPage] = useState<Page>("overview");
  const [wfId, setWfId] = useState<string | null>(null);
  const [outbox, setOutbox] = useState<string | null>(null);
  const [focusKey] = useState(0);
  const [avaOpen, setAvaOpen] = useState(() => read("lemeau.ava") !== "closed");
  const [side, setSide] = useState<"left" | "right">(() => (read("lemeau.ava.side") === "left" ? "left" : "right"));
  const toggleAva = (open: boolean) => { setAvaOpen(open); write("lemeau.ava", open ? "open" : "closed"); };
  const swapSide = () => { const n = side === "right" ? "left" : "right"; setSide(n); write("lemeau.ava.side", n); };
  const ask = (t: string) => { toggleAva(true); setOutbox(t); };
  // Collapse after ~90s of no input (this session only; the saved preference is untouched). A click on the avatar reopens it.
  useEffect(() => {
    if (!avaOpen) return;
    let t = setTimeout(() => setAvaOpen(false), 90000);
    const bump = () => { clearTimeout(t); t = setTimeout(() => setAvaOpen(false), 90000); };
    const ev = ["pointermove", "keydown", "pointerdown", "scroll"] as const;
    ev.forEach((e) => window.addEventListener(e, bump, { passive: true }));
    return () => { clearTimeout(t); ev.forEach((e) => window.removeEventListener(e, bump)); };
  }, [avaOpen]);
  const [toast, setToast] = useState<string | null>(null);
  useEffect(() => { const h = (e: Event) => setToast((e as CustomEvent<string>).detail); window.addEventListener("lemeau:nudge", h); return () => window.removeEventListener("lemeau:nudge", h); }, []);
  const data = useData();
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setAvaOpen(true); write("lemeau.ava", "open"); setTimeout(() => input.current?.focus(), 0); }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "j") { e.preventDefault(); setAvaOpen((o) => { write("lemeau.ava", o ? "closed" : "open"); return !o; }); }
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, []);
  const who = profile.profile.preferred_name ?? email.split("@")[0];
  const attention = needsAttention(data);
  const [seed, setSeed] = useState<string | null>(null);
  const go = (p: string) => { setWfId(null); setSeed(null); setPage(p as Page); };
  const startBuild = (sentence: string) => { setWfId(null); setSeed(sentence); setPage("build"); };
  const [editId, setEditId] = useState<string | null>(null);
  const [ws, setWs] = useState(false);
  const workspace = (id: string | null = null) => { setEditId(id); setWs(true); };
  const open = (id: string) => workspace(id);
  const create = () => workspace(null);

  return (
    <>
    <div className="shell">
      <nav className="sidebar" aria-label="Main">
        <div className="logo-wrap"><Logo small /></div>
        {NAV.map(({ id, label, Icon }) => (
          <button key={id} className="nav-item" aria-current={page === id && !wfId ? "page" : undefined} onClick={() => go(id)}><Icon size={16} />{label}</button>))}
        <button className="btn primary create-btn" onClick={create}><Plus size={15} />Create Workflow</button>

        <div className="side-h">Recent Workflows <button onClick={() => go("automations")}>View all</button></div>
        {data.workflows.length === 0 && <div className="muted" style={{ padding: "4px 10px", fontSize: 12 }}>{data.loaded ? "None yet" : "Loading…"}</div>}
        {data.workflows.slice(0, 5).map((w) => (
          <button key={w.id} className="recent" onClick={() => open(w.id)}><GitBranch size={14} color="#7B7D8E" /><span className="name">{w.name}</span>
            <span className={`dotc ${w.status === "active" ? "" : w.status === "error" ? "bad" : "warn"}`} /></button>))}

        {attention.length > 0 && (<>
          <div className="side-h">Needs Attention ({attention.length})</div>
          {attention.slice(0, 3).map((a) => (
            <button key={a.id} className="needs-item" onClick={() => go(a.target)}>
              <span className={`ico ${a.kind}`}>{a.kind === "danger" ? <CircleAlert size={15} /> : <AlertTriangle size={15} />}</span><span>{a.title}</span></button>))}</>)}

        <div className="userrow">
          <div className="initials" aria-hidden>{who.slice(0, 2).toUpperCase()}</div>
          <div className="who"><b>{who}</b><span>{email}</span></div>
          <button className="icon-btn" aria-label="Sign out" onClick={onLogout}><LogOut size={15} /></button>
        </div>
      </nav>
      <div className={`workspace ${side} ${avaOpen ? "" : "no-ava"}`}>
        <header className="topbar">
          <label className="search"><Search size={15} /><span className="sr-only">Ask {companion.name}</span>
            <input ref={input} placeholder={`Search workflows, tools, or ask ${companion.name}…`}
              onKeyDown={(e) => { if (e.key === "Enter" && e.currentTarget.value.trim()) { ask(e.currentTarget.value.trim()); e.currentTarget.value = ""; e.currentTarget.blur(); } }} /><kbd>⌘ K</kbd></label>
          <div className="top-right">
            <Notifications go={go} openWorkflow={open} />
            <div className="avatar-top" aria-hidden>{who.slice(0, 2).toUpperCase()}</div>
          </div>
        </header>
        <main className="main" id="main">
          {guest && (
            <div className="demo-bar" role="status">
              <span><b>Demo.</b> Sample emails, nothing is sent{guest.expires ? `, and this session ends ${new Date(guest.expires).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}` : ""}.</span>
              <button className="btn primary" onClick={onLogout}>Create a free account</button>
            </div>)}
          {page === "overview" && <Overview data={data} who={who} build={startBuild} focusKey={focusKey} go={go} open={open} workspace={() => workspace(null)} />}
          {page === "build" && <Build name={companion.name} portrait={companion.avatar.portrait} seed={seed} open={open} go={go} workspace={workspace} />}
          {page === "automations" && (wfId ? <WorkflowView id={wfId} back={() => setWfId(null)} edit={workspace} /> : <Automations data={data} open={open} />)}
          {page === "operations" && <Operations data={data} open={open} />}
          {page === "connections" && <Connections data={data} refresh={data.refresh} />}
          {page === "knowledge" && <Soon title="Knowledge" text="Notes, documents and examples your companion can learn from. Coming later." />}
          {page === "templates" && <Soon title="Templates" text="More ready-made workflows are coming. For now, start from the Build page or the template cards on Overview." />}
          {page === "settings" && <Settings email={email} guest={!!guest} onEdit={onEdit} onLogout={onLogout} />}
        </main>
        <CompanionPanel companion={companion} profile={profile} onProfile={onProfile} onEdit={onEdit} inputRef={input}
          outbox={outbox} clearOutbox={() => setOutbox(null)} data={data} attention={attention} go={go}
          onHide={() => toggleAva(false)} side={side} onSide={swapSide} />
        {!avaOpen && (
          <button className="ava-fab" onClick={() => toggleAva(true)} aria-label={`Open ${companion.name}`} title="Open (Ctrl+J)">
            <img src={portraitUrl(companion.avatar.portrait)} alt="" /><span>Ask {companion.name}</span></button>)}
      </div>
      {toast && <Nudge floating portrait={portraitUrl(companion.avatar.portrait)} name={companion.name} text={toast} action="Open notifications" onAct={() => { setToast(null); go("operations"); }} onClose={() => setToast(null)} />}
      <span hidden><ChevronRight /><Cog /></span>
    </div>
    {ws && <Workspace key={editId ?? "new"} name={companion.name} portrait={portraitUrl(companion.avatar.portrait)} editId={editId} data={data}
      back={() => { setWs(false); data.refresh(); }} open={() => { setWs(false); go("automations"); }} />}
    </>
  );
}
