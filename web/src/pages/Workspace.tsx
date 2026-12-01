import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowLeftToLine, ArrowRightToLine, Bell, Plus, Save, Search, Trash2, Wand2, X } from "lucide-react";
import { ApiError, api } from "../api";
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
const show = (v: unknown): string => (typeof v === "string" ? v : Array.isArray(v) ? v.join("\n") : v && typeof v === "object" ? Object.keys(v).join("\n") : "");
function parse(f: Field, text: string, cur: unknown): unknown {
  if (Array.isArray(cur)) return text.split("\n");
  if (cur && typeof cur === "object") return Object.fromEntries(text.split("\n").map((k) => k.trim()).filter(Boolean).map((k) => [k, (cur as Record<string, unknown>)[k] ?? "string"]));
  return f.key === "spreadsheet_id" || f.key === "channel" ? cleanAnswer(`.${f.key}`, text) : text;
}
const plainError = (code: string | null) => !code ? "Something went wrong." : /auth|credential|token|reconnect/i.test(code) ? "A connection needs to be reconnected." : /rate|limit|429/i.test(code) ? "An app asked Lemeau to slow down." : /missing|param|ask/i.test(code) ? "A Lem is missing a setting." : "A step failed. Open Operations for details.";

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

  useEffect(() => {
    if (editId) {
      api.workflow(editId).then((w) => { setSpec(w.spec as Spec); setStatus(w.status); setWf(w.id); setSaved(true); setReady(true); }).catch(() => { setErr("Couldn't open this workflow."); setReady(true); });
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

  const add = (type: string) => {
    const next = addLem(spec, type);
    if (next === spec) return;
    const id = lemOf(type)?.kind === "trigger" ? next.trigger.id : next.steps[next.steps.length - 1].id;
    change(next); setSel(id); setPicker(false); setQ(""); setFlash(id); setTimeout(() => setFlash(null), 1100);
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

  if (!ready) return <div className="ws"><div className="panel muted" style={{ margin: 24 }}>Loading…</div></div>;
  return (
    <div className="ws" role="dialog" aria-label="Workspace">
      <header className="ws-top">
        <button className="btn link" onClick={back}><ArrowLeft size={14} />Back to Lemeau</button>
        <input className="ws-name" aria-label="Workflow name" value={spec.meta.name} maxLength={80}
          onChange={(e) => change({ ...spec, meta: { ...spec.meta, name: e.target.value } })} />
        <span className={`tag ${running ? "ok" : "warn"}`}>{running ? "running" : saved ? "saved" : "draft"}</span>
        <span className="grow" />
        {running && <span className="muted" style={{ fontSize: 12 }}>Pause it from Automations to edit.</span>}
        <button className="btn primary" disabled={busy || running || problems.length > 0 || !dirty} onClick={save} title={problems[0] ?? ""}><Save size={14} />{busy ? "Saving…" : "Save"}</button>
      </header>

      <div className="ws-body">
        <section className="ws-canvas" aria-label="Your Lems" onClick={() => setSel(null)}>
          <ol className={`ws-row ${zap ? "all-zap" : ""}`}>
            {nodes.map((n, i) => { const info = nodeInfo(n.type), trig = i === 0, needs = JSON.stringify(n.params ?? {}).includes("<ASK:") || (lemOf(n.type)?.provider && !n.credential); return (
              <Fragment key={n.id}>
                <li>
                  <button className={`lemcard ${trig ? "trigger" : ""} ${sel === n.id ? "on" : ""} ${flash === n.id ? "flash" : ""}`} aria-pressed={sel === n.id}
                    onClick={(e) => { e.stopPropagation(); setSel(sel === n.id ? null : n.id); }}>
                    <span className="lem-tile"><AppMark name={info.mark} size={26} /></span>
                    <span className="lem-no">{trig ? "Starts when" : `Lem ${i}`}</span>
                    <b>{info.label}</b>
                    <span className={`f-status ${needs ? "warn" : "ok"}`}>{needs ? "Needs you" : "Ready"}</span>
                  </button>
                </li>
                {i < nodes.length - 1 && <li className={`lk ${flash && (flash === nodes[i + 1].id) ? "hot" : ""}`} aria-hidden><span className="zap" /></li>}
              </Fragment>); })}
            {nodes.length > 0 && <li className="lk dim" aria-hidden />}
            <li><button className="lemcard add" onClick={(e) => { e.stopPropagation(); setPicker(true); setSel(null); }}><Plus size={22} /><b>Add a Lem</b><span className="muted">{nodes.length === 0 ? "Start with what kicks it off" : "Search by app or action"}</span></button></li>
          </ol>
          {nodes.length === 0 && <p className="ws-empty">A workflow is a line of Lems. The first one starts it, the rest do the work. Add your first Lem.</p>}
        </section>

        {(picker || picked) && (
          <aside className="ws-side" aria-label={picker ? "Add a Lem" : "Lem settings"} onClick={(e) => e.stopPropagation()}>
            {picker ? (<>
              <div className="ws-side-h"><b>Add a Lem</b><button className="icon-btn" aria-label="Close" onClick={() => setPicker(false)}><X size={15} /></button></div>
              <label className="search ws-search"><Search size={14} /><span className="sr-only">Search Lems</span><input ref={search_} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search: gmail, slack, claude, sheet…" /></label>
              {(["trigger", "action", "logic"] as const).map((k) => { const list = search(q, k); return list.length === 0 ? null : (
                <div key={k}><h4 className="ws-h4">{k === "trigger" ? "Starts the workflow" : k === "action" ? "Does something" : "Decides"}</h4>
                  {list.map((l) => { const blocked = !l.built || (l.kind === "trigger" && !!spec.trigger); return (
                    <button key={l.type} className="pick" disabled={blocked} onClick={() => add(l.type)} title={l.kind === "trigger" && spec.trigger ? "Remove the current start Lem first." : ""}>
                      <span className="lem-tile sm"><AppMark name={l.mark} size={18} /></span><span><b>{l.label}</b><small>{l.plain}</small></span>
                      {!l.built && <span className="tag soon">Coming later</span>}</button>); })}</div>); })}
              {search(q).length === 0 && <p className="muted">No Lem matches that. Try an app name.</p>}
            </>) : picked && lem && (<>
              <div className="ws-side-h"><span className="lem-tile sm"><AppMark name={nodeInfo(picked.type).mark} size={18} /></span><b>{lem.label}</b><button className="icon-btn" aria-label="Close" onClick={() => setSel(null)}><X size={15} /></button></div>
              <p className="muted" style={{ margin: "0 0 10px", fontSize: 12.5 }}>{lem.plain}</p>
              {lem.provider && (<label className="fld"><span>Connection</span>
                <select value={picked.credential ?? ""} onChange={(e) => change(setCredential(spec, picked.id, e.target.value))}>
                  <option value="">Choose one…</option>{creds(lem.provider).map((c) => <option key={c.ref} value={c.ref}>{c.account_label || c.ref}</option>)}</select>
                {creds(lem.provider).length === 0 && <small>None yet. Add one in Connections{lem.provider === "llm" ? ' under "Connect your own AI model"' : ""}.</small>}</label>)}
              {lem.fields.map((f) => { const cur = picked.params?.[f.key]; const val = show(cur); const asked = val.includes("<ASK:"); return (
                <label className="fld" key={f.key}><span>{f.label}</span>
                  {f.long ? <textarea rows={3} value={val} placeholder={f.placeholder} onChange={(e) => change(setParam(spec, picked.id, f.key, parse(f, e.target.value, cur)))} />
                    : <input value={val} placeholder={f.placeholder} onChange={(e) => change(setParam(spec, picked.id, f.key, parse(f, e.target.value, cur)))} />}
                  {asked ? <small className="need">{val.replace(/^[^]*?<ASK:\s*/, "").replace(/>[^]*$/, "")}</small> : f.hint && <small>{f.hint}</small>}</label>); })}
              <div className="ws-actions">
                {picked.id !== spec.trigger?.id && (<>
                  <button className="btn" onClick={() => change(moveLem(spec, picked.id, -1))} disabled={spec.steps[0]?.id === picked.id}><ArrowLeftToLine size={14} />Earlier</button>
                  <button className="btn" onClick={() => change(moveLem(spec, picked.id, 1))} disabled={spec.steps[spec.steps.length - 1]?.id === picked.id}><ArrowRightToLine size={14} />Later</button></>)}
                <button className="btn danger" onClick={() => { change(removeLem(spec, picked.id)); setSel(null); }}><Trash2 size={14} />Remove</button>
              </div>
              <div className="ws-fix">
                <b><Wand2 size={14} />Ask {name} to fix this Lem</b>
                <textarea rows={2} value={note} maxLength={600} onChange={(e) => setNote(e.target.value)} placeholder="Optional: what is wrong? For example, I do not know the channel." />
                <button className="btn primary" onClick={askFix} disabled={fixing}>{fixing ? `${name} is looking…` : `Ask ${name}`}</button>
                {fix && (<div className="fixbox" role="status">
                  {fix.spec ? (<><p>{fix.plain_summary || `${name} has a corrected version.`}</p>
                    {fix.needs.length > 0 && <p className="muted">Still needs you: {fix.needs.map((n) => n.question).join(" ")}</p>}
                    <div className="ws-actions"><button className="btn primary" onClick={apply}>Apply</button><button className="btn" onClick={() => setFix(null)}>Dismiss</button></div></>)
                    : <p>{name} couldn't make a safe fix. {fix.problems[0] ?? ""}</p>}</div>)}
              </div>
            </>)}
          </aside>)}
      </div>

      {err && <div className="ws-err" role="alert">{err}</div>}
      {saved && wf && !dirty && !running && (
        <div className="ws-rehearse"><Rehearsal key={`${wf}-${spec.meta.name}-${JSON.stringify(spec).length}`} id={wf} name={spec.meta.name} onLive={() => { setStatus("active"); data.refresh(); open(wf); }} /></div>)}

      <footer className="ws-strip" aria-label="How it is running">
        <b>How it is running</b>
        {!wf ? <span className="muted">Save it first. Its runs will show up here.</span> : recent.length === 0 ? <span className="muted">No runs yet.</span> :
          recent.map((r) => (<span key={r.id} className={`run ${r.status === "failed" ? "bad" : r.status === "succeeded" || r.status === "success" ? "ok" : ""}`} title={r.status === "failed" ? plainError(r.error_code) : r.status}>
            <i />{r.status === "failed" ? plainError(r.error_code) : r.status}<small>{ago(r.created_at)}</small></span>))}
        <span className="grow" />
        <button className="btn link" disabled title="Email alerts come in a later phase"><Bell size={13} />Email me when it fails <span className="tag soon">Coming soon</span></button>
      </footer>

      <aside className="ws-nora" aria-label={`${name}, your companion`}>
        <img src={portrait} alt="" />
        <span>{hint ?? `Click a Lem to set it up. I can fix one if it gets stuck.`}</span>
      </aside>
    </div>);
}
