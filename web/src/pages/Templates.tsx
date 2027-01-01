import { useEffect, useState } from "react";
import { ArrowRight, Check, ChevronDown } from "lucide-react";
import { api, ApiError, type TemplateInfo, type TemplatesResponse } from "../api";
import type { Credential } from "../types";

const KEY = (id: string) => `lemeau.tpl.${id}`;
const load = (id: string): boolean[] => { try { return JSON.parse(localStorage.getItem(KEY(id)) ?? "[]"); } catch { return []; } };
const NAME: Record<string, string> = { google: "Google", sheets: "Google Sheets", slack: "Slack", discord: "Discord", telegram: "Telegram", notion: "Notion", airtable: "Airtable", none: "Nowhere" };
const PROV = (o: string) => (o === "sheets" ? "google" : o);

/** The steps a first-time person follows to try a template end to end. */
const stepsFor = (t: TemplateInfo, sink: string, notify: string): string[] => [
  t.sheet && sink === "sheets" ? `Make a Google Sheet with a tab called "${t.sheet.name}" and these headers in row 1: ${t.sheet.headers.join(" | ")}.` : "Make the place it will save to, with the columns listed in the setup.",
  "On Connections, connect every app this template uses.",
  "Fill in the setup below and press Build it. The workspace opens with every Lem ready.",
  "Fill in anything marked Needs you, then Save.",
  "Press Rehearse with sample emails. Nothing is sent. Check what it says it would add.",
  `Press Turn it on, then send yourself an email like the sample. Check the new row${notify !== "none" ? " and your " + NAME[notify] + " message" : ""}.`,
];

/** Ready-made workflows. Choose where to save and where to be told, answer a few questions, and Lemeau builds it with no AI needed. */
export function Templates({ name, open: openWorkflow, connect }: { name: string; open: (id: string) => void; connect: () => void }) {
  const [res, setRes] = useState<TemplatesResponse | null | false>(null);
  const [creds, setCreds] = useState<Credential[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [steps, setSteps] = useState<string | null>(null);
  const [ans, setAns] = useState<Record<string, Record<string, string>>>({});
  const [done, setDone] = useState<Record<string, boolean[]>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api.templates().then((r) => { setRes(r); setDone(Object.fromEntries(r.templates.map((t) => [t.id, load(t.id)]))); }).catch(() => setRes(false));
    api.credentials().then(setCreds).catch(() => setCreds([]));
  }, []);
  const a = (id: string) => ans[id] ?? {};
  const set = (id: string, k: string, v: string) => { setAns({ ...ans, [id]: { ...a(id), [k]: v } }); setErr(null); };
  const tick = (id: string, i: number) => {
    const cur = [...(done[id] ?? [])]; cur[i] = !cur[i];
    setDone({ ...done, [id]: cur }); try { localStorage.setItem(KEY(id), JSON.stringify(cur)); } catch { /* private mode */ }
  };
  const healthy = (p: string) => creds.some((c) => c.provider === p && c.status === "healthy");

  async function build(t: TemplateInfo, sink: string, notify: string) {
    setBusy(true); setErr(null);
    try {
      const r = await api.buildTemplate(t.id, { ...a(t.id), sink, notify });
      openWorkflow(r.id);
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't build that. Try again."); }
    finally { setBusy(false); }
  }

  return (
    <section className="tpl-page">
      <h1>Templates</h1>
      <p className="muted">Pick one, choose where it saves and where you are told, and {name} builds it. Nothing goes live until you rehearse it.</p>
      {res === null ? <p className="muted">Loading…</p> : res === false || res.templates.length === 0 ? <p className="muted">Couldn't load templates. Try again in a moment.</p> : (
        <div className="tpl-grid">
          {res.templates.map((t) => {
            const on = sel === t.id, A = a(t.id);
            const sink = t.sink ? A.sink ?? "sheets" : "", notify = A.notify ?? (t.sink ? "slack" : "slack");
            const notifies = t.sink ? res.notifies : res.notifies.filter((n) => n !== "none");
            const needs = ["google", ...(t.sink ? [PROV(sink)] : []), ...(notify === "none" ? [] : [notify])].filter((p, i, l) => l.indexOf(p) === i);
            const missing = needs.filter((p) => !healthy(p));
            const asks = [...(t.sink ? res.details[sink] ?? [] : []), ...(res.details[notify] ?? [])];
            const st = stepsFor(t, sink, notify), n = (done[t.id] ?? []).filter(Boolean).length;
            return (
              <div className="tpl" key={t.id}>
                <div className="top"><div><b>{t.title}</b><p>{t.sentence}</p></div></div>
                <div className="tpl-act">
                  <button className="btn primary sm" aria-expanded={on} onClick={() => { setSel(on ? null : t.id); setErr(null); }}>Set it up <ArrowRight size={13} /></button>
                  <button className="btn sm" aria-expanded={steps === t.id} onClick={() => setSteps(steps === t.id ? null : t.id)}>Try it step by step{n ? ` (${n}/${st.length})` : ""}<ChevronDown size={13} /></button></div>
                {on && (
                  <div className="tpl-setup">
                    {t.sink && (<label className="fld"><span>Save to</span>
                      <select value={sink} onChange={(e) => set(t.id, "sink", e.target.value)}>{res.sinks.map((o) => <option key={o} value={o}>{NAME[o] ?? o}</option>)}</select></label>)}
                    <label className="fld"><span>Tell me in</span>
                      <select value={notify} onChange={(e) => set(t.id, "notify", e.target.value)}>{notifies.map((o) => <option key={o} value={o}>{NAME[o] ?? o}</option>)}</select></label>
                    {asks.map((d) => (
                      <label className="fld" key={d.key}><span>{d.label}</span>
                        <input value={A[d.key] ?? ""} placeholder={d.placeholder} onChange={(e) => set(t.id, d.key, e.target.value)} />
                        {d.hint && <small>{d.hint}</small>}</label>))}
                    <label className="fld"><span>Which emails</span>
                      <input value={A.query ?? t.query} onChange={(e) => set(t.id, "query", e.target.value)} /><small>A Gmail search. The default fits this template.</small></label>
                    <div className="conn-chips" aria-label="Connections this template needs">
                      {needs.map((p) => <span key={p} className={`tag ${healthy(p) ? "ok" : "warn"}`}>{NAME[p] ?? p}{healthy(p) ? " connected" : " not connected"}</span>)}
                      {missing.length > 0 && <button className="btn sm" onClick={connect}>Connect</button>}</div>
                    <small className="muted">Leave a link blank if you want to fill it in later. The workspace asks for it.</small>
                    <button className="btn primary" disabled={busy || missing.length > 0} onClick={() => build(t, sink, notify)}>{busy ? "Building…" : "Build it"}</button>
                    {missing.length > 0 && <small className="need">Connect {missing.map((p) => NAME[p] ?? p).join(" and ")} first.</small>}
                    {err && <p role="alert" className="need" style={{ margin: 0 }}>{err}</p>}
                  </div>)}
                {steps === t.id && (
                  <ol className="tpl-steps">
                    {st.map((s, i) => (<li key={i}><button className={`tick ${done[t.id]?.[i] ? "on" : ""}`} aria-pressed={!!done[t.id]?.[i]} aria-label={`Step ${i + 1} done`} onClick={() => tick(t.id, i)}>{done[t.id]?.[i] && <Check size={12} />}</button><span>{s}</span></li>))}
                    {t.samples.length > 0 && <li className="tpl-sample"><span><b>Sample email to send yourself:</b> {t.samples[0].subject}. {t.samples[0].snippet}</span></li>}
                  </ol>)}
              </div>); })}
        </div>)}
    </section>);
}
