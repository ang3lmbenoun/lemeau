import { Fragment, useEffect, useState } from "react";
import { ArrowLeft, Info, Plus } from "lucide-react";
import { api } from "../api";
import { nodeInfo } from "../lib/nodes";
import type { NodeEntry, SpecNode, WorkflowDetail } from "../types";

const text = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v, null, 1));
const GROUPS: { kind: NodeEntry["kind"]; label: string }[] = [{ kind: "trigger", label: "Triggers" }, { kind: "action", label: "Actions" }, { kind: "logic", label: "Logic" }];

export function WorkflowView({ id, back }: { id: string; back: () => void }) {
  const [wf, setWf] = useState<WorkflowDetail | null>(null);
  const [err, setErr] = useState("");
  const [sel, setSel] = useState<SpecNode | null>(null);
  const [tools, setTools] = useState<NodeEntry[]>([]);
  const [note, setNote] = useState(false);
  useEffect(() => { setWf(null); setSel(null); api.workflow(id).then(setWf).catch(() => setErr("Couldn't open this workflow.")); }, [id]);
  useEffect(() => { api.nodes().then(setTools).catch(() => setTools([])); }, []);

  if (err) return <div className="panel error">{err}</div>;
  if (!wf) return <div className="panel muted">Loading…</div>;
  const nodes = [wf.spec.trigger, ...wf.spec.steps];

  return (
    <div>
      <button className="btn link" onClick={back}><ArrowLeft size={14} />All automations</button>
      <div className="page-h"><h1>{wf.name}</h1><span className={`tag ${wf.status === "active" ? "ok" : wf.status === "error" ? "bad" : "warn"}`}>{wf.status}</span><span className="muted">version {wf.version}</span></div>
      {wf.plain_summary && <p className="wf-summary">{wf.plain_summary}</p>}
      <div className="wf-body">
        <aside className="wf-tools" aria-label="Tools"><h3>Tools</h3>
          {GROUPS.map((g) => { const list = tools.filter((t) => t.kind === g.kind); return list.length === 0 ? null : (
            <div key={g.kind}><h4>{g.label}</h4>{list.map((t) => { const i = nodeInfo(t.type); return (
              <div className="tool" key={t.type} title={i.plain}><span className="ico"><i.Icon size={13} /></span><span>{i.label}</span>{!t.built && <span className="tag soon">soon</span>}</div>); })}</div>); })}
        </aside>
        <section className="wf-canvas" aria-label="Workflow steps">
          <div className="wf-bar"><span className="grow">{nodes.length} nodes · click one to see its settings</span>
            {note && <span className="tag">Placing tools arrives in Phase 3</span>}</div>
          <div className="wf-stage">
            {nodes.map((n, i) => { const info = nodeInfo(n.type); return (
              <Fragment key={n.id}>
                <button className={`node ${i === 0 ? "trigger" : ""}`} aria-pressed={sel?.id === n.id} onClick={() => setSel(sel?.id === n.id ? null : n)}>
                  <span className="step-no">{i === 0 ? "Trigger" : i}</span>
                  <span className="nh"><span className="ico"><info.Icon size={15} /></span><span><b>{info.label}</b><small>{n.type}</small></span></span>
                  <span className="tags">{n.risk?.sends_to_third_party && <span className="tag warn">Sends data out</span>}{n.approval && n.approval !== "none" && <span className="tag">Asks first</span>}</span>
                </button>
                <span className="link" aria-hidden />
              </Fragment>); })}
            <button className="add-node" aria-label="Add tool" onClick={() => setNote(true)}><Plus size={16} /></button>
          </div>
        </section>
      </div>
      <div className="panel wf-inspect">
        {sel ? (<><b style={{ color: "var(--ink)" }}>{nodeInfo(sel.type).label}</b> <span className="muted">· {nodeInfo(sel.type).plain}</span>
          <dl className="kv">{sel.credential && (<><dt>Account</dt><dd>{sel.credential}</dd></>)}
            {Object.entries(sel.params ?? {}).map(([k, v]) => (<Fragment key={k}><dt>{k}</dt><dd>{text(v)}</dd></Fragment>))}</dl></>)
          : <span className="muted" style={{ display: "flex", gap: 7, alignItems: "center" }}><Info size={14} />Select a node to see what it does and how it's set up.</span>}
      </div>
    </div>);
}
