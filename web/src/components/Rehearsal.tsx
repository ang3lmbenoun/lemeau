import { useEffect, useRef, useState } from "react";
import { CheckCircle2, PlayCircle, TriangleAlert } from "lucide-react";
import { ApiError, api } from "../api";
import type { RehearsalReport } from "../types";

/** Rehearse a saved draft, show the plain-words result, and turn it on once a rehearsal has passed. */
export function Rehearsal({ id, name, onLive }: { id: string; name: string; onLive?: () => void }) {
  const [rep, setRep] = useState<RehearsalReport | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState(false);
  const [samples, setSamples] = useState<Record<string, unknown>[]>([]);
  useEffect(() => { api.sampleEmails(id).then((r) => setSamples(r.samples)).catch(() => undefined); }, [id]);
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  async function run(payloads?: Record<string, unknown>[]) {
    setBusy(true); setErr(""); setRep({ status: "running", headline: "Rehearsing…", items: [] });
    try {
      await api.rehearse(id, payloads);
      for (let i = 0; i < 40 && alive.current; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        const r = await api.rehearsal(id);
        setRep(r);
        if (r.status !== "running") break;
      }
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't start the rehearsal."); setRep(null); }
    finally { setBusy(false); }
  }
  async function turnOn() {
    setBusy(true); setErr("");
    try { await api.activate(id); setLive(true); onLive?.(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't turn it on."); }
    finally { setBusy(false); }
  }

  const done = rep && rep.status !== "running";
  return (
    <div className="rehearsal" style={{ marginTop: 12 }}>
      {live ? (
        <b style={{ color: "var(--ink)", display: "flex", gap: 7, alignItems: "center" }}><CheckCircle2 size={16} color="var(--ok)" />It's on. {name} is watching it.</b>
      ) : (<>
        {!rep && <button className="btn" onClick={() => void run()} disabled={busy}><PlayCircle size={15} /> Rehearse (nothing is sent)</button>}
        {!rep && samples.length > 0 && <button className="btn" style={{ marginLeft: 8 }} onClick={() => void run(samples)} disabled={busy}>Rehearse with {samples.length} sample emails</button>}
        {rep?.status === "running" && <div className="muted" role="status">Rehearsing with sample data. Nothing is being sent…</div>}
        {done && (
          <div className="panel" role="status">
            <b style={{ color: "var(--ink)", display: "flex", gap: 7, alignItems: "center" }}>
              {rep.status === "passed" ? <CheckCircle2 size={16} color="var(--ok)" /> : <TriangleAlert size={16} />}{rep.headline}</b>
            <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{rep.items.map((x, i) => <li key={i}>{x.ok ? "" : "Problem: "}{x.text}</li>)}</ul>
            {!!rep.problems?.length && <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{rep.problems.slice(0, 3).map((x, i) => <li key={i}>{x}</li>)}</ul>}
            <p className="muted" style={{ margin: "8px 0 0", fontSize: 11.5 }}>Nothing was sent to anyone.</p>
            <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
              {rep.status === "passed" && <button className="btn primary" onClick={() => void turnOn()} disabled={busy}>Turn it on</button>}
              <button className="btn" onClick={() => void run()} disabled={busy}>Rehearse again</button>
              {samples.length > 0 && <button className="btn" onClick={() => void run(samples)} disabled={busy}>Try sample emails</button>}
            </div>
          </div>)}
      </>)}
      {err && <div className="error" role="alert" style={{ marginTop: 8 }}>{err}</div>}
    </div>);
}
