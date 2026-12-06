import { useEffect, useState } from "react";
import { ArrowRight, Check, ChevronDown } from "lucide-react";
import { api } from "../api";

type T = Awaited<ReturnType<typeof api.templates>>["templates"][number];
const KEY = (id: string) => `lemeau.tpl.${id}`;
const load = (id: string): boolean[] => { try { return JSON.parse(localStorage.getItem(KEY(id)) ?? "[]"); } catch { return []; } };

/** The steps a first-time person follows to try a template end to end. */
const stepsFor = (t: T): string[] => [
  t.sheet ? `Make a Google Sheet called "${t.sheet.name}" with these headers in row 1: ${t.sheet.headers.join(" | ")}.` : "Make the Google Sheet it will write to, with a header row.",
  "On Connections, connect Google and Slack, and save your AI key.",
  "Press Use this template. Check that the companion built four Lems: Gmail, read the email, Sheets, Slack.",
  "In the workspace, fill in every Lem marked Needs you (the sheet and the Slack channel), then Save.",
  "Press Rehearse with sample emails. Nothing is sent. Check the rows it says it would add.",
  "Press Turn it on, then send yourself a real email like the sample. Check the new sheet row and the Slack message.",
];

/** Ready-made starting points. Picking one hands its sentence to Build, where the companion turns it into steps. */
export function Templates({ name, build }: { name: string; build: (sentence: string) => void }) {
  const [list, setList] = useState<T[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [done, setDone] = useState<Record<string, boolean[]>>({});
  useEffect(() => { api.templates().then((r) => { setList(r.templates); setDone(Object.fromEntries(r.templates.map((t) => [t.id, load(t.id)]))); }).catch(() => setList([])); }, []);
  const tick = (id: string, i: number) => {
    const cur = [...(done[id] ?? [])]; cur[i] = !cur[i];
    setDone({ ...done, [id]: cur }); try { localStorage.setItem(KEY(id), JSON.stringify(cur)); } catch { /* private mode */ }
  };
  return (
    <section className="tpl-page">
      <h1>Templates</h1>
      <p className="muted">Pick one and {name} builds the steps. You can change anything before it runs, and nothing goes live until you rehearse it.</p>
      {list === null ? <p className="muted">Loading…</p> : list.length === 0 ? <p className="muted">Couldn't load templates. Try again in a moment.</p> : (
        <div className="tpl-grid">
          {list.map((t) => { const steps = stepsFor(t), n = (done[t.id] ?? []).filter(Boolean).length; return (
            <div className="tpl" key={t.id}>
              <div className="top"><div><b>{t.title}</b><p>{t.sentence}</p></div></div>
              <div className="tpl-act">
                <button className="btn primary sm" onClick={() => build(t.sentence)}>Use this template <ArrowRight size={13} /></button>
                <button className="btn sm" aria-expanded={open === t.id} onClick={() => setOpen(open === t.id ? null : t.id)}>Try it step by step{n ? ` (${n}/${steps.length})` : ""}<ChevronDown size={13} /></button></div>
              {open === t.id && (
                <ol className="tpl-steps">
                  {steps.map((s, i) => (<li key={i}><button className={`tick ${done[t.id]?.[i] ? "on" : ""}`} aria-pressed={!!done[t.id]?.[i]} aria-label={`Step ${i + 1} done`} onClick={() => tick(t.id, i)}>{done[t.id]?.[i] && <Check size={12} />}</button><span>{s}</span></li>))}
                  {t.samples && t.samples.length > 0 && <li className="tpl-sample"><span><b>Sample email to send yourself:</b> {t.samples[0].subject}. {t.samples[0].snippet}</span></li>}
                </ol>)}
            </div>); })}
        </div>)}
    </section>);
}
