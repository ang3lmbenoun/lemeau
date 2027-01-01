import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ChevronUp, Clock, History, Layers, XCircle, Volume2, VolumeX, ArrowLeft, ChevronDown, ArrowLeftToLine, ArrowRightToLine, FlaskConical, Plus, Save, Search, Sparkles, Trash2, Wand2, X } from "lucide-react";
import { ApiError, api } from "../api";
import { Logo } from "../components/Logo";
import { Nudge } from "../components/Nudge";
import { setSound, soundOn, zap as playZap } from "../lib/sound";
import { Rehearsal } from "../components/Rehearsal";
import { ago, type Data } from "../lib/data";
import { lemOf, search, type Field } from "../lib/catalog";
import { AppMark } from "../lib/marks";
import { nodeInfo } from "../lib/nodes";
import { addLem, blank, blockers, moveLem, nodesOf, removeLem, setCredential, setParam, type Spec } from "../lib/specEdit";
import { cleanAnswer } from "../lib/spec";
import type { Proposal } from "../types";

const DRAFT = "lemeau.workspace";
const readDraft = (): { spec: Spec; wf: string | null } | null => { try { const v = localStorage.getItem(DRAFT); return v ? JSON.parse(v) : null; } catch { return null; } };
const saveDraft = (v: unknown) => { try { v ? localStorage.setItem(DRAFT, JSON.stringify(v)) : localStorage.removeItem(DRAFT); } catch { /* private mode */ } };

const label = (t: string) => nodeInfo(t).label;
/** Turns a field's stored value into text a person can edit, and back. */
const show = (v: unknown, f?: Field): string => (f?.map && v && typeof v === "object" && !Array.isArray(v) ? Object.entries(v as Record<string, unknown>).map(([k, x]) => `${k} = ${x}`).join("\n") : typeof v === "string" ? v : Array.isArray(v) ? v.join("\n") : v && typeof v === "object" ? Object.keys(v).join("\n") : "");
function parse(f: Field, text: string, cur: unknown): unknown {
  if (f.map) return Object.fromEntries(text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => { const i = l.indexOf("="); return i < 0 ? [l, ""] : [l.slice(0, i).trim(), l.slice(i + 1).trim()]; }));
  if (Array.isArray(cur)) return text.split("\n");
  if (cur && typeof cur === "object") return Object.fromEntries(text.split("\n").map((k) => k.trim()).filter(Boolean).map((k) => [k, (cur as Record<string, unknown>)[k] ?? "string"]));
  return f.key === "spreadsheet_id" || f.key === "channel" ? cleanAnswer(`.${f.key}`, text) : text;
}
const plainError = (code: string | null, plain?: string | null) => plain ? plain : !code ? "Something went wrong." : /auth|credential|token|reconnect/i.test(code) ? "A connection needs to be reconnected." : /rate|limit|429/i.test(code) ? "An app asked Lemeau to slow down." : /missing|param|ask/i.test(code) ? "A Lem is missing a setting." : "A step failed. Open Operations for details.";

export function Workspace({ name, portrait, editId, data, back, open }: {
  name: string; portrait: string; editId: string | null; data: Data & { refresh: () => void }; back: () => void; open: (id: string) => void }) {
  const [spec, setSpec] = useState<Spec>(() => blank());
  const [wf, setWf] = useState<string | null>(editId);
  const [status, setStatus] = useState<string>("draft");
  const [ready, setReady] = useState(false);
  const [saved, setSaved] = useState(false);
  const [sel, setSel] = useState<string | null>(null);
  const [picker, setPicker] = useState(false);
  const [q, setQ] = useState("");
  const [flash, setFlash] = useState<string | null>(null);
  const [zap, setZap] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [fix, setFix] = useState<Proposal | null>(null);
  const [fixing, setFixing] = useState(false);
  const [dirty, setDirty] = useState(false);
  const search_ = useRef<HTMLInputElement>(null);
  const [tab, setTab] = useState<"overview" | "runs" | "settings" | "versions">("overview");
  const [version, setVersion] = useState(1);
  const [emailOn, setEmailOn] = useState(false);
  useEffect(() => { api.notifications().then((r) => setEmailOn(r.email_enabled)).catch(() => undefined); }, []);
  const sumRef = useRef<HTMLInputElement>(null);
  const rehearseRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (editId) {
      api.workflow(editId).then((w) => { setSpec(w.spec as Spec); setStatus(w.status); setVersion(w.version); setWf(w.id); setSaved(true); setReady(true); }).catch(() => { setErr("Couldn't open this workflow."); setReady(true); });
    } else {
      const d = readDraft();
      if (d?.spec) { setSpec(d.spec); setWf(d.wf); setDirty(true); }
      setReady(true);
    }
  }, [editId]);
  useEffect(() => { if (ready && !editId) saveDraft(spec.trigger || spec.steps.length ? { spec, wf } : null); }, [spec, wf, ready, editId]);
  useEffect(() => { if (picker) setTimeout(() => search_.current?.focus(), 0); }, [picker]);
  useEffect(() => { const k = (e: KeyboardEvent) => { if (e.key === "Escape") { setPicker(false); setSel(null); } }; window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, []);

  const change = (s: Spec) => { setSpec(s); setDirty(true); setSaved(false); setFix(null); setErr(""); };
  const nodes = nodesOf(spec);
  const picked = nodes.find((n) => n.id === sel) ?? null;
  const problems = useMemo(() => blockers(spec, label), [spec]);
  const running = status === "active";
  const [snd, setSnd] = useState(soundOn());
  const [pill, setPill] = useState(true);
  const [hushed, setHushed] = useState<string[]>([]);
  const needsOf = (n: (typeof nodes)[number]) => JSON.stringify(n.params ?? {}).includes("<ASK:") ? "is missing a setting" : lemOf(n.type)?.provider && !n.credential ? "needs a connection" : null;
  const nudged = nodes.find((n) => needsOf(n) && !hushed.includes(n.id) && n.id !== sel) ?? null;

  const add = (type: string) => {
    const next = addLem(spec, type);
    if (next === spec) return;
    const id = lemOf(type)?.kind === "trigger" ? next.trigger.id : next.steps[next.steps.length - 1].id;
    playZap(); change(next); setSel(id); setPicker(false); setQ(""); setFlash(id); setTimeout(() => setFlash(null), 1100);
  };

  async function save() {
    setBusy(true); setErr("");
    try {
      if (wf) await api.updateWorkflow(wf, spec); else { const r = await api.createWorkflow(spec); setWf(r.id); }
      setSaved(true); setDirty(false); setZap(true); setTimeout(() => setZap(false), 1600); data.refresh();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't save."); }
    finally { setBusy(false); }
  }
  async function askFix() {
    if (!picked) return;
    setFixing(true); setErr(""); setFix(null);
    try { setFix(await api.fix(spec, picked.id, note)); }
    catch (e) { setErr(e instanceof ApiError ? e.message : `${name} couldn't look at this right now.`); }
    finally { setFixing(false); }
  }
  const apply = () => { if (fix?.spec) { change(fix.spec as Spec); setNote(""); } };

  const recent = wf ? data.runs.filter((r) => r.workflow_id === wf).slice(0, 5) : [];
  const creds = (p: string | null | undefined) => data.credentials.filter((c) => c.provider === p);
  const lem = picked ? lemOf(picked.type) : undefined;
  const hint = problems[0] ?? (dirty ? "Looks good. Save it, then rehearse before turning it on." : null);

  const okRun = (st: string) => st === "succeeded" || st === "success";
  const failed = recent.filter((r) => r.status === "failed").length;
  const needsCount = nodes.filter((n) => JSON.stringify(n.params ?? {}).includes("<ASK:") || (lemOf(n.type)?.provider && !n.credential)).length;
  const summary = spec.meta.plain_summary ?? "";
  const runTable = (list: typeof recent) => list.length === 0 ? <p className="muted ws-note">{wf ? "No runs yet. Rehearse it to see what it would do." : "Save it first. Its runs will show up here."}</p> : (
    <table className="table ws-table"><thead><tr><th>Run</th><th>When</th><th>Result</th></tr></thead><tbody>
      {list.map((r) => <tr key={r.id}><td><code>{r.id.slice(0, 8)}</code></td><td className="muted">{ago(r.created_at)}</td>
        <td><span className={`dotc ${okRun(r.status) ? "" : r.status === "failed" ? "bad" : "warn"}`} /> {r.status === "failed" ? plainError(r.error_code, r.plain) : r.status}</td></tr>)}</tbody></table>);

  if (!ready) return <div className="ws"><div className="panel muted" style={{ margin: 24 }}>Loading…</div></div>;
  return (
    <div className="ws" role="dialog" aria-label="Workspace">
      <header className="ws-top">
        <button className="btn ghost" onClick={back}><ArrowLeft size={14} />Back to Lemeau</button>
        <span className="ws-logo"><Logo small /></span>
        <span className="grow" />
        <button className="icon-btn" aria-label={snd ? "Mute sound" : "Unmute sound"} title={snd ? "Sound on" : "Sound off"} onClick={() => { setSound(!snd); setSnd(!snd); }}>{snd ? <Volume2 size={16} /> : <VolumeX size={16} />}</button>
        <span className="env"><i />{running ? "Live" : saved && !dirty ? "Rehearsal" : "Draft"}<ChevronDown size={14} /></span>
        <button className="btn" disabled={busy || running || problems.length > 0 || !dirty} onClick={save} title={problems[0] ?? ""}><Save size={14} />{busy ? "Saving…" : "Save"}</button>
        <button className="btn" disabled={busy || running} onClick={() => (dirty && problems.length === 0 ? save() : rehearseRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }))}><FlaskConical size={14} />Rehearse</button>
        <button className="btn primary" disabled={!saved || dirty || running} title={!saved || dirty ? "Save first, then rehearse" : ""}
          onClick={() => rehearseRef.current?.scrollIntoView({ behavior: "smooth", block: "center" })}>Publish</button>
      </header>

      <div className="ws-body">
        <main className="ws-main" onClick={() => { setSel(null); setPicker(false); }}>
          <div className="ws-card" onClick={(e) => e.stopPropagation()}>
            <div className="ws-title">
              <div><span className="ws-eyebrow">Workflow</span>
                <div className="ws-name-row">
                  <input className="ws-name" aria-label="Workflow name" value={spec.meta.name} maxLength={80} onChange={(e) => change({ ...spec, meta: { ...spec.meta, name: e.target.value } })} />
                  <span className={`tag ${running ? "ok" : "warn"}`}>{running ? "live" : saved && !dirty ? "saved" : "draft"}</span></div></div>
              <nav className="ws-tabs" aria-label="Sections">
                <button aria-current={tab === "overview"} onClick={() => setTab("overview")}>Overview</button>
                <button aria-current={tab === "runs"} onClick={() => setTab("runs")}>Runs</button>
                <button aria-current={tab === "settings"} onClick={() => setTab("settings")}>Settings</button>
                <button aria-current={tab === "versions"} onClick={() => setTab("versions")}>Versions</button></nav>
            </div>
            <input ref={sumRef} className="ws-sum" aria-label="What it does" value={summary} maxLength={200} placeholder="Say what it does in one sentence"
              onChange={(e) => change({ ...spec, meta: { ...spec.meta, plain_summary: e.target.value } })} />
            <div className="ws-meta"><span><FlaskConical size={13} />{wf ? `Version ${version}` : "Not saved yet"}</span>
              {recent[0] && <span><Clock size={13} />Last run {ago(recent[0].created_at)}</span>}
              <button className="btn link" onClick={() => setTab("versions")}><History size={13} />Version history</button></div>
            {running && <p className="muted ws-note">It is live. Pause it from Automations to edit.</p>}

            {tab === "overview" ? (<>
              <div className="ws-nora-box"><img src={portrait} alt="" /><div><b>{name} understands this workflow</b><p>{summary || "Add a Lem to begin. I will describe the workflow here in plain words."}</p></div>
                <button className="btn" onClick={() => sumRef.current?.focus()}>Edit with {name}</button></div>

              <ol className={`ws-row ${zap ? "all-zap" : ""}`} aria-label="Your Lems">
                {nodes.map((n, i) => { const info = nodeInfo(n.type), trig = i === 0, needs = JSON.stringify(n.params ?? {}).includes("<ASK:") || (lemOf(n.type)?.provider && !n.credential); return (
                  <Fragment key={n.id}>
                    <li className="lem-li">
                      <button className={`lemcard ${trig ? "trigger" : ""} ${sel === n.id ? "on" : ""} ${flash === n.id ? "flash" : ""}`} aria-pressed={sel === n.id}
                        onClick={(e) => { e.stopPropagation(); setPicker(false); setSel(sel === n.id ? null : n.id); }}>
                        <span className="lem-tile"><AppMark name={info.mark} size={20} /></span>
                        <b>{i + 1}. {info.label}</b>
                        <span className="lem-sub">{lemOf(n.type)?.plain}</span>
                        <span className={`lem-state ${needs ? "warn" : "ok"}`}><i />{needs ? "Needs you" : "Ready"}</span>
                      </button>
                      {nudged?.id === n.id && <Nudge portrait={portrait} name={name} text={`${info.label} ${needsOf(n)}. Open it and I will help.`} action="Open it"
                        onAct={() => setSel(n.id)} onClose={() => setHushed((h) => [...h, n.id])} />}</li>
                    {i < nodes.length - 1 && <li className={`lk ${flash === nodes[i + 1].id ? "hot" : ""}`} aria-hidden><span className="zap" /></li>}
                  </Fragment>); })}
                {nodes.length > 0 && <li className="lk dim" aria-hidden />}
                <li><button className="lemcard add" onClick={(e) => { e.stopPropagation(); setPicker(true); setSel(null); }}><Plus size={18} /><b>Add a Lem</b><span className="lem-sub">{nodes.length === 0 ? "Start with what kicks it off" : "Search by app or action"}</span></button></li>
              </ol>

              <h3 className="ws-h3">Workflow insights</h3>
              <div className="ws-insights">
                <div><Layers size={18} /><span><b>{nodes.length}</b>Lems</span></div><div className={needsCount ? "warn" : ""}><AlertCircle size={18} /><span><b>{needsCount}</b>Need you</span></div>
                <div><Clock size={18} /><span><b>{recent.length}</b>Recent runs</span></div><div className={failed ? "bad" : ""}><XCircle size={18} /><span><b>{failed}</b>Failed</span></div></div>

              {saved && wf && !dirty && !running && (<div ref={rehearseRef}><h3 className="ws-h3"><FlaskConical size={14} />Rehearsal</h3>
                <Rehearsal key={`${wf}-${JSON.stringify(spec).length}`} id={wf} name={spec.meta.name} onLive={() => { setStatus("active"); data.refresh(); open(wf); }} /></div>)}

              <h3 className="ws-h3">How it is running</h3>
              {runTable(recent)}
              <p className="muted ws-note">Email me when it fails: <b>{emailOn ? "on" : "off"}</b>{emailOn ? "" : " (add the SMTP_ settings to .env)"}</p>
            </>) : tab === "runs" ? runTable(wf ? data.runs.filter((r) => r.workflow_id === wf).slice(0, 20) : [])
              : tab === "settings" ? (<dl className="kv" style={{ marginTop: 14 }}><dt>Name</dt><dd>{spec.meta.name}</dd><dt>State</dt><dd>{running ? "Live" : saved ? "Saved, not live" : "Draft"}</dd><dt>Lems</dt><dd>{nodes.length}</dd></dl>)
              : (<table className="table ws-table" style={{ marginTop: 14 }}><thead><tr><th>Version</th><th>State</th></tr></thead><tbody><tr><td>{wf ? `Version ${version}` : "Not saved yet"}</td><td>{dirty ? "Unsaved changes" : "Current"}</td></tr></tbody></table>)}
            {err && <div className="ws-err" role="alert">{err}</div>}
          </div>
        </main>

        <aside className="ws-side" aria-label={picker ? "Add a Lem" : "Lem settings"} onClick={(e) => e.stopPropagation()}>
          {picker ? (<>
            <div className="ws-side-h"><b>Add a Lem</b><button className="icon-btn" aria-label="Close" onClick={() => setPicker(false)}><X size={15} /></button></div>
            <label className="search ws-search"><Search size={14} /><span className="sr-only">Search Lems</span><input ref={search_} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search: gmail, slack, claude, sheet…" /></label>
            {(["trigger", "action", "logic"] as const).map((k) => { const list = search(q, k); return list.length === 0 ? null : (
              <div key={k}><h4 className="ws-h4">{k === "trigger" ? "Starts the workflow" : k === "action" ? "Does something" : "Decides"}</h4>
                {list.map((l) => { const blocked = !l.built || (l.kind === "trigger" && !!spec.trigger); return (
                  <button key={l.type} className="pick" disabled={blocked} onClick={() => add(l.type)} title={l.kind === "trigger" && spec.trigger ? "Remove the current start Lem first." : ""}>
                    <span className="lem-tile sm"><AppMark name={l.mark} size={16} /></span><span><b>{l.label}</b><small>{l.plain}</small></span>
                    {!l.built && <span className="tag soon">Coming later</span>}</button>); })}</div>); })}
            {search(q).length === 0 && <p className="muted">No Lem matches that. Try an app name.</p>}
          </>) : picked && lem ? (<>
            <div className="ws-side-h"><span className="lem-tile sm"><AppMark name={nodeInfo(picked.type).mark} size={16} /></span>
              <div style={{ flex: 1, minWidth: 0 }}><b>{lem.label}</b><span className="tag">{picked.id === spec.trigger?.id ? "Trigger" : "Step"}</span></div>
              <button className="icon-btn" aria-label="Close" onClick={() => setSel(null)}><X size={15} /></button></div>
            <p className="muted" style={{ margin: 0, fontSize: 12 }}>{lem.plain}</p>
            {lem.provider && (<label className="fld"><span>Connection</span>
              <select value={picked.credential ?? ""} onChange={(e) => change(setCredential(spec, picked.id, e.target.value))}>
                <option value="">Choose one…</option>{creds(lem.provider).map((c) => <option key={c.ref} value={c.ref}>{c.account_label || c.ref}</option>)}</select>
              {creds(lem.provider).length === 0 && <small>None yet. Add one in Connections{lem.provider === "llm" ? ' under "Connect your own AI model"' : ""}.</small>}</label>)}
            {lem.fields.map((f) => { const cur = picked.params?.[f.key]; const val = show(cur, f); const asked = val.includes("<ASK:"); return (
              <label className="fld" key={f.key}><span>{f.label}</span>
                {f.long ? <textarea rows={3} value={val} placeholder={f.placeholder} onChange={(e) => change(setParam(spec, picked.id, f.key, parse(f, e.target.value, cur)))} />
                  : <input value={val} placeholder={f.placeholder} onChange={(e) => change(setParam(spec, picked.id, f.key, parse(f, e.target.value, cur)))} />}
                {asked ? <small className="need">{val.replace(/^[^]*?<ASK:\s*/, "").replace(/>[^]*$/, "")}</small> : f.hint && <small>{f.hint}</small>}</label>); })}
            <div className="ws-actions">
              {picked.id !== spec.trigger?.id && (<>
                <button className="btn sm" onClick={() => change(moveLem(spec, picked.id, -1))} disabled={spec.steps[0]?.id === picked.id}><ArrowLeftToLine size={13} />Earlier</button>
                <button className="btn sm" onClick={() => change(moveLem(spec, picked.id, 1))} disabled={spec.steps[spec.steps.length - 1]?.id === picked.id}><ArrowRightToLine size={13} />Later</button></>)}
              <button className="btn sm danger" onClick={() => { change(removeLem(spec, picked.id)); setSel(null); }}><Trash2 size={13} />Remove</button></div>
            <div className="ws-fix">
              <b><Wand2 size={14} />Ask {name} to fix this Lem</b>
              <textarea rows={2} value={note} maxLength={600} onChange={(e) => setNote(e.target.value)} placeholder="Optional: what is wrong?" />
              <button className="btn primary" onClick={askFix} disabled={fixing}>{fixing ? `${name} is looking…` : `Ask ${name}`}</button>
              {fix && (<div className="fixbox" role="status">
                {fix.spec ? (<><p>{fix.plain_summary || `${name} has a corrected version.`}</p>
                  {fix.needs.length > 0 && <p className="muted">Still needs you: {fix.needs.map((n) => n.question).join(" ")}</p>}
                  <div className="ws-actions"><button className="btn primary sm" onClick={apply}>Apply</button><button className="btn sm" onClick={() => setFix(null)}>Dismiss</button></div></>)
                  : <p>{name} couldn't make a safe fix. {fix.problems[0] ?? ""}</p>}</div>)}
            </div>
          </>) : (<div className="ws-hint"><Sparkles size={18} /><b>Click a Lem to set it up</b><p className="muted">Or add one with "Add a Lem". {hint ?? ""}</p></div>)}
        </aside>
      </div>

      <button className={`ws-nora ${pill ? "" : "min"}`} aria-expanded={pill} aria-label={`${name}, your companion`} onClick={() => setPill(!pill)}><img src={portrait} alt="" />{pill && <span><b>{name}</b><small>{hint ?? "I'm here to help"}</small></span>}{pill && <ChevronUp size={15} />}</button>
    </div>);
}
