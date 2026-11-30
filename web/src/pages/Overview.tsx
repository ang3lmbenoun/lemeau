import { useEffect, useRef, useState } from "react";
import { ArrowRight, Bot, Building2, Database, FileText, Filter, Home, Megaphone, Plug, Send, Sparkles, UserPlus, Workflow as WfIcon, Briefcase, FileInput } from "lucide-react";
import { ago, type Data } from "../lib/data";

const SUGGEST = ["When a new lead arrives, add it to a sheet", "Watch my inbox and detect invoices", "Post a Slack note when a job email arrives"];
const TEMPLATES = [
  { t: "Lead Qualification", d: "Score and route incoming leads automatically.", Icon: Filter },
  { t: "Job Opportunities Tracker", d: "Capture job emails and track opportunities.", Icon: Briefcase },
  { t: "Invoice Processing", d: "Extract invoice data and send it to your tools.", Icon: FileText },
  { t: "Property Follow-Up", d: "Automate follow-ups and reminders.", Icon: Home },
  { t: "Client Onboarding", d: "Set up new clients across your tools.", Icon: UserPlus },
  { t: "Content Publishing", d: "Create, schedule and publish content.", Icon: Megaphone },
];

export function Overview({ data, who, ask, focusKey, go, open }: { data: Data; who: string; ask: (t: string) => void; focusKey: number; go: (p: string) => void; open: (id: string) => void }) {
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { if (focusKey) input.current?.focus(); }, [focusKey]);
  const send = (t: string) => { if (t.trim()) { ask(t.trim()); setText(""); } };
  const name = (id: string) => data.workflows.find((w) => w.id === id)?.name ?? "Workflow";

  return (
    <div>
      <div className="eyebrow">Your AI operating system</div>
      <h1 className="hero">What would you like to automate today?</h1>
      <form className="prompt-box" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <Sparkles size={17} color="#7C6CF5" />
        <input ref={input} value={text} onChange={(e) => setText(e.target.value)} placeholder="Describe a workflow…" aria-label="Describe a workflow" />
        <button className="go" aria-label="Send to your companion" disabled={!text.trim()}><Send size={15} /></button>
      </form>
      <div className="suggest">{SUGGEST.map((s) => <button key={s} className="chip" onClick={() => send(s)}>{s}</button>)}</div>
      <p className="muted" style={{ margin: "4px 0 0", fontSize: 11.5 }}>{who}, your companion can talk an idea through now. Building it for you arrives in Phase 3.</p>

      <div className="sec-h"><h2>Quick actions</h2></div>
      <div className="qa-grid">
        <button className="qa" onClick={() => input.current?.focus()}><span className="ico lg"><WfIcon size={18} /></span><span><b>Create Workflow</b><small>Build from a prompt</small></span></button>
        <button className="qa" disabled style={{ opacity: .6 }}><span className="ico lg"><Bot size={18} /></span><span><b>Create Agent</b><small>Phase 3</small></span></button>
        <button className="qa" onClick={() => go("templates")}><span className="ico lg"><FileInput size={18} /></span><span><b>Import Template</b><small>Start from a blueprint</small></span></button>
        <button className="qa" onClick={() => go("connections")}><span className="ico lg"><Database size={18} /></span><span><b>Connect App</b><small>Link your tools</small></span></button>
      </div>

      <div className="sec-h"><h2>Popular templates</h2><button onClick={() => go("templates")}>View all <ArrowRight size={11} style={{ verticalAlign: -1 }} /></button></div>
      <div className="tpl-grid">
        {TEMPLATES.map(({ t, d, Icon }) => (
          <div className="tpl" key={t}><div className="top"><span className="ico lg"><Icon size={18} /></span><div><b>{t}</b><p>{d}</p></div></div>
            <div className="bot"><span className="tag soon">Phase 3</span></div></div>))}
      </div>

      <div className="sec-h"><h2>Recent activity</h2><button onClick={() => go("operations")}>View all <ArrowRight size={11} style={{ verticalAlign: -1 }} /></button></div>
      {data.runs.length === 0 ? <div className="panel muted">{data.loaded ? "Nothing has run yet." : "Loading…"}</div> : (
        <table className="table"><thead><tr><th>Workflow</th><th>Status</th><th>Last run</th></tr></thead><tbody>
          {data.runs.slice(0, 5).map((r) => (
            <tr key={r.id} className="click" onClick={() => open(r.workflow_id)}><td>{name(r.workflow_id)}</td>
              <td><span className={`dotc ${r.status === "succeeded" ? "" : r.status === "failed" ? "bad" : "warn"}`} /> {r.status}</td><td>{ago(r.created_at)}</td></tr>))}
        </tbody></table>)}
      <div style={{ display: "none" }}><Building2 /><Plug /></div>
    </div>);
}
