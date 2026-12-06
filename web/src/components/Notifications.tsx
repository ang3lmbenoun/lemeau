import { useCallback, useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import { api } from "../api";
import { ago } from "../lib/data";
import type { Notice } from "../types";

const BUTTON: Record<Notice["action"], string> = { reconnect: "Open Connections", edit: "Open the workflow", retry: "Open the workflow", wait: "Open the workflow", none: "Open the workflow" };

/** The bell: plain-words messages about runs that need the person, each with the one button that fixes it. */
export function Notifications({ go, openWorkflow }: { go: (page: string) => void; openWorkflow: (id: string) => void }) {
  const [items, setItems] = useState<Notice[]>([]);
  const [unread, setUnread] = useState(0);
  const [emailOn, setEmailOn] = useState(false);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const seen = useRef<number | null>(null);
  const load = useCallback(() => { api.notifications().then((r) => { if (seen.current !== null && r.unread > seen.current && r.items[0]) window.dispatchEvent(new CustomEvent("lemeau:nudge", { detail: r.items[0].title })); seen.current = r.unread; setItems(r.items); setUnread(r.unread); setEmailOn(r.email_enabled); }).catch(() => undefined); }, []);
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, [load]);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  const act = (n: Notice) => {
    api.readNotice(n.id).then(load).catch(() => undefined);
    setOpen(false);
    if (n.action === "reconnect" || !n.workflow_id) go("connections"); else openWorkflow(n.workflow_id);
  };
  return (
    <div className="notif" ref={box}>
      <button className="icon-btn bell" aria-label={unread ? `Notifications, ${unread} new` : "Notifications"} aria-expanded={open} onClick={() => setOpen(!open)}>
        <Bell size={17} />{unread > 0 && <span className="n" />}</button>
      {open && (
        <div className="notif-pop" role="dialog" aria-label="Notifications">
          <div className="notif-h"><b>Notifications</b>
            {unread > 0 && <button className="btn link" onClick={() => api.readAllNotices().then(load)}>Mark all read</button>}</div>
          {items.length === 0 ? <p className="muted notif-empty">Nothing needs you. If a workflow fails, you will see it here{emailOn ? " and get an email" : ""}.</p> : (
            <ul>{items.map((n) => (
              <li key={n.id} className={n.read_at ? "" : "new"}>
                <b>{n.title}</b><p>{n.body}</p>
                <div className="notif-f"><span className="muted">{ago(n.created_at)}</span>
                  <button className="btn sm" onClick={() => act(n)}>{BUTTON[n.action]}</button></div></li>))}</ul>)}
          <div className="notif-foot muted">{emailOn ? "Email alerts are on." : "Email alerts are off. Add the SMTP_ settings to .env to turn them on."}</div>
        </div>)}
    </div>);
}
