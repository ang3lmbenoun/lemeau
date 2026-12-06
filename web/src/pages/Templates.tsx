import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { api } from "../api";

type T = { id: string; title: string; sentence: string };

/** Ready-made starting points. Picking one hands its sentence to Build, where the companion turns it into steps. */
export function Templates({ name, build }: { name: string; build: (sentence: string) => void }) {
  const [list, setList] = useState<T[] | null>(null);
  useEffect(() => { api.templates().then((r) => setList(r.templates)).catch(() => setList([])); }, []);
  return (
    <section className="tpl-page">
      <h1>Templates</h1>
      <p className="muted">Pick one and {name} builds the steps. You can change anything before it runs, and nothing goes live until you rehearse it.</p>
      {list === null ? <p className="muted">Loading…</p> : list.length === 0 ? <p className="muted">Couldn't load templates. Try again in a moment.</p> : (
        <div className="tpl-grid">
          {list.map((t) => (
            <div className="tpl" key={t.id}>
              <div className="top"><div><b>{t.title}</b><p>{t.sentence}</p></div></div>
              <button className="btn primary sm" onClick={() => build(t.sentence)}>Use this template <ArrowRight size={13} /></button>
            </div>))}
        </div>)}
    </section>);
}
