import { useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Sparkles, TriangleAlert } from "lucide-react";
import { ApiError, api } from "../api";
import { portraitUrl } from "../portraits";
import { FlowGraph, type Guide } from "../components/FlowGraph";
import { Rehearsal } from "../components/Rehearsal";
import { applyAnswers } from "../lib/spec";
import { describeNode } from "../lib/describe";
import type { Proposal, SpecNode } from "../types";

const EXAMPLES = ["When a job email arrives, pull out the company, role and status, add it to my Job Tracker sheet, and tell me in Slack."];

const MISSING = new Set(["credential.missing", "credential.unknown", "credential.unhealthy"]);
const PROVIDER: Record<string, string> = { "gmail.new_message": "Google", "sheets.upsert_row": "Google", "slack.post_message": "Slack", "ai.agent": "an AI model" };

/** The node a validator path points at: an id, "trigger", or "steps[i]". */
function nodeOf(path: string, nodes: SpecNode[]): SpecNode | undefined {
  const base = path.split(".")[0];
  const m = /^steps\[(\d+)\]/.exec(base);
  return nodes.find((n) => n.id === base) ?? (base === "trigger" ? nodes[0] : m ? nodes[Number(m[1]) + 1] : undefined);
}

export function Build({ name, portrait, seed, open, go, workspace }: { workspace?: (id: string) => void; name: string; portrait?: string; seed?: string | null; open: (id: string) => void; go: (p: string) => void }) {
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [p, setP] = useState<Proposal | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [missing, setMissing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [starters, setStarters] = useState<{ id: string; title: string; sentence: string }[]>(EXAMPLES.map((x, i) => ({ id: String(i), title: "Job tracker", sentence: x })));
  const restored = useRef(false);

  // Starter sentences, and the proposal that was open before a refresh.
  useEffect(() => {
    api.templates().then((r) => r.templates.length && setStarters(r.templates)).catch(() => {});
    if (seed) { restored.current = true; setMsg(seed); void build(seed); return; }   // a sentence from the Overview starts a fresh build
    api.getDraft().then((r) => {
      restored.current = true;
      if (r.draft) { setMsg(r.draft.message); setP(r.draft.proposal); setAnswers(r.draft.answers ?? {}); }
    }).catch(() => { restored.current = true; });
  }, []);
  useEffect(() => {
    if (!restored.current || !p?.ok || saved) return;
    const t = setTimeout(() => { api.putDraft({ message: msg, proposal: p, answers }).catch(() => {}); }, 600);
    return () => clearTimeout(t);
  }, [p, answers, msg, saved]);

  const spec = useMemo(() => (p?.spec ? applyAnswers(p.spec, answers) : null), [p, answers]);
  const nodes = spec ? [spec.trigger, ...spec.steps] : [];
  const callouts = useMemo(() => {
    const out: Record<string, string> = {};
    for (const i of p?.issues ?? []) {
      if (i.severity !== "warning" || MISSING.has(i.code)) continue;
      const n = nodeOf(i.path, nodes);
      if (n && !out[n.id]) out[n.id] = i.message.charAt(0).toUpperCase() + i.message.slice(1);
    }
    for (const n of nodes) if (n.risk?.sends_to_third_party && !out[n.id]) out[n.id] = "This sends information to someone outside your account.";
    return out;
  }, [p, nodes]);
  const providers = useMemo(() => {
    const out = new Set<string>();
    for (const i of p?.issues ?? []) if (MISSING.has(i.code)) { const n = nodeOf(i.path, nodes); out.add(PROVIDER[n?.type ?? ""] ?? "an app"); }
    return [...out];
  }, [p, nodes]);
  const firstOpen = nodes.find((n) => describeNode(n).needs.length > 0);
  const guide: Guide | undefined = portrait ? {
    portrait: portraitUrl(portrait), name, focusId: (firstOpen ?? nodes[0])?.id ?? null,
    say: firstOpen ? `needs a detail here: ${describeNode(firstOpen).needs[0]}` : "Everything is filled in. Read it once, then save.",
  } : undefined;

  async function build(text?: string) {
    const said = (text ?? msg).trim();
    if (said.length < 3 || busy) return;
    setBusy(true); setErr(""); setP(null); setAnswers({}); setSaved(null); setMissing(false);
    try { setP(await api.propose(said)); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't reach the server."); }
    finally { setBusy(false); }
  }
  async function save() {
    if (!p?.spec || !spec) return;
    if (p.needs.some((n) => !answers[n.path]?.trim())) { setMissing(true); return; }
    setSaving(true); setErr("");
    try { const r = await api.createWorkflow(spec); setSaved(r.id); api.clearDraft().catch(() => {}); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Couldn't save this workflow."); }
    finally { setSaving(false); }
  }

  return (
    <div className="build">
      <h1 className="hero" style={{ marginBottom: 4 }}>Build a workflow with {name}</h1>
      <p className="muted" style={{ margin: "0 0 12px" }}>Describe it in a sentence. {name} proposes the steps, you check them, and nothing runs until you say so.</p>
      <div className="prompt-box">
        <Sparkles size={16} color="var(--primary)" aria-hidden />
        <textarea className="build-in" rows={2} aria-label="Describe the workflow" value={msg} placeholder="What should happen, and when?"
          onChange={(e) => setMsg(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void build(); } }} />
        <button className="btn primary" onClick={() => void build()} disabled={busy || msg.trim().length < 3}>{busy ? "Thinking…" : "Build"}</button>
      </div>
      {!p && !busy && <div className="chips" style={{ marginTop: 8 }}>{starters.map((t) => <button key={t.id} className="chip" title={t.sentence} onClick={() => setMsg(t.sentence)}>{t.title}</button>)}</div>}
      {err && <div className="panel error" role="alert" style={{ marginTop: 12 }}>{err}</div>}
      {busy && <div className="panel muted" style={{ marginTop: 12 }}>{name} is working out the steps. This takes a few seconds.</div>}

      {p && !p.ok && (
        <div className="panel" style={{ marginTop: 12 }} role="alert"><b style={{ color: "var(--ink)", display: "flex", gap: 7, alignItems: "center" }}><TriangleAlert size={15} />I couldn't build that one yet</b>
          <p style={{ margin: "6px 0" }}>I tried {p.tries} times. Try saying it a little differently, or one step at a time. Here is what got in the way:</p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>{p.problems.slice(0, 4).map((x, i) => <li key={i}>{x.slice(0, 200)}</li>)}</ul></div>)}

      {p?.ok && spec && (
        <div className="build-body">
          <section className="build-graph" aria-label="Proposed workflow">
            <div className="wf-bar"><span className="grow">{name}'s proposal · {nodes.length} steps · nothing has run</span></div>
            <div className="build-stage"><FlowGraph nodes={nodes} callouts={callouts} guide={guide} /></div>
            {providers.length > 0 && !saved && (
              <div className="panel bad-conn" role="status" style={{ margin: "0 16px 10px" }}>
                <span>Connect {providers.join(" and ")} first, or this can't run.</span>
                <button className="btn" onClick={() => go("connections")}>Open Connections</button></div>)}
            <p className="wf-summary" style={{ margin: "0 16px 14px" }}>{spec.meta.plain_summary || p.plain_summary}</p>
          </section>
          <aside className="panel build-q" aria-label="Questions">
            {saved ? (
              <div><b style={{ color: "var(--ink)", display: "flex", gap: 7, alignItems: "center" }}><CheckCircle2 size={16} color="var(--ok)" />Saved as a draft</b>
                <p style={{ margin: "6px 0 10px" }}>It's not running. Rehearse it to see what it would do. Nothing is sent.</p>
                <button className="btn" onClick={() => open(saved)}>Open workflow</button>{" "}
                {workspace && <><button className="btn" onClick={() => workspace(saved)}>Open in workspace</button>{" "}</>}
                <button className="btn" onClick={() => go("connections")}>Check connections</button>
                <Rehearsal id={saved} name={name} /></div>
            ) : (<>
              <b style={{ color: "var(--ink)" }}>{p.needs.length === 0 ? "Nothing else needed" : `${name} needs ${p.needs.length} ${p.needs.length === 1 ? "answer" : "answers"}`}</b>
              {p.needs.map((n) => (
                <div className="field" key={n.path} style={{ marginTop: 9 }}>
                  <label htmlFor={`q-${n.path}`}>{n.question.charAt(0).toUpperCase() + n.question.slice(1)}</label>
                  <input id={`q-${n.path}`} value={answers[n.path] ?? ""} onChange={(e) => setAnswers({ ...answers, [n.path]: e.target.value })}
                    aria-invalid={missing && !answers[n.path]?.trim()} /></div>))}
              {missing && <div className="error" role="alert" style={{ marginTop: 8 }}>Answer each question first so nothing is left blank.</div>}
              <button className="btn primary" style={{ width: "100%", justifyContent: "center", marginTop: 12 }} onClick={() => void save()} disabled={saving}>{saving ? "Saving…" : "Save as draft"}</button>
              <p className="muted" style={{ margin: "8px 0 0", fontSize: 11.5 }}>It saves as a draft. It won't run or send anything until you rehearse it and turn it on.</p></>)}
          </aside>
        </div>)}
    </div>);
}
