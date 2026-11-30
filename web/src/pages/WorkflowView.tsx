import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, Info, Plus } from "lucide-react";
import { api } from "../api";
import { nodeInfo } from "../lib/nodes";
import type { NodeEntry, SpecNode, WorkflowDetail } from "../types";

const text = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v, null, 1));

export function WorkflowView({ id, back }: { id: string; back: () => void }) {
  const [wf, setWf] = useState<WorkflowDetail | null>(null);
  const [err, setErr] = useState("");
  const [sel, setSel] = useState<SpecNode | null>(null);
  const [palette, setPalette] = useState<NodeEntry[] | null>(null);
  const [showPalette, setShowPalette] = useState(false);
  useEffect(() => { setWf(null); setSel(null); api.workflow(id).then(setWf).catch(() => setErr("Couldn't open this workflow.")); }, [id]);
  useEffect(() => { if (showPalette && !palette) api.nodes().then(setPalette).catch(() => setPalette([])); }, [showPalette, palette]);

  if (err) return <div className="panel error">{err}</div>;
  if (!wf) return <div className="panel muted">Loading…</div>;
  const nodes = [wf.spec.trigger, ...wf.spec.steps];

  return (
    <div>
      <button className="btn link" onClick={back}><ArrowLeft size={14} />All automations</button>
      <div className="page-h"><h1>{wf.name}</h1><span className={`tag ${wf.status === "active" ? "ok" : wf.status === "error" ? "bad" : "warn"}`}>{wf.status}</span><span className="muted">version {wf.version}</span></div>
      {wf.plain_summary && <p className="wf-summary">{wf.plain_summary}</p>}
      <div className="flow" aria-label="Workflow steps">
        {nodes.map((n, i) => {
          const info = nodeInfo(n.type);
          return (
            <div key={n.id} style={{ display: "flex", alignItems: "stretch" }}>
              <button className="node" aria-pressed={sel?.id === n.id} onClick={() => setSel(sel?.id === n.id ? null : n)}>
                <span className="nh"><span className="ico"><info.Icon size={16} /></span><span><small>{i === 0 ? "Trigger" : `Step ${i}`}</small><b>{info.label}</b></span></span>
                <small>{info.plain}</small>
                <span className="tags">{n.risk?.sends_to_third_party && <span className="tag warn">Sends data out</span>}{n.approval && n.approval !== "none" && <span className="tag">Asks first</span>}</span>
              </button>
              <span className="link-arrow"><ArrowRight size={16} /></span>
            </div>);
        })}
        <button className="add-node" onClick={() => setShowPalette(!showPalette)} aria-expanded={showPalette}><Plus size={18} />Add tool</button>
      </div>
      {showPalette && (
        <div className="panel" style={{ marginTop: 12 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}><Info size={14} color="#7C6CF5" /><span className="muted">These are the tools Lemeau knows. Placing them on the canvas arrives in Phase 3.</span></div>
          <div className="palette">{(palette ?? []).map((p) => { const i = nodeInfo(p.type); return (
            <div className="pal" key={p.type}><span className="ico"><i.Icon size={15} /></span><span><b>{i.label}</b><small>{p.kind}{p.provider ? ` · ${p.provider}` : ""}</small></span>{!p.built && <span className="tag soon" style={{ marginLeft: "auto" }}>soon</span>}</div>); })}</div>
        </div>)}
      {sel && (
        <div className="panel" style={{ marginTop: 12 }}>
          <b style={{ color: "var(--ink)" }}>{nodeInfo(sel.type).label}</b> <span className="muted">· {sel.type}</span>
          <dl className="kv" style={{ marginTop: 10 }}>
            {sel.credential && (<><dt>Account</dt><dd>{sel.credential}</dd></>)}
            {Object.entries(sel.params ?? {}).map(([k, v]) => (<><dt key={`${k}k`}>{k}</dt><dd key={`${k}v`}>{text(v)}</dd></>))}
          </dl>
        </div>)}
    </div>);
}
