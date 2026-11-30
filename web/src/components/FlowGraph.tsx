import { Fragment } from "react";
import { ArrowRight, Check, CircleHelp } from "lucide-react";
import { describeNode } from "../lib/describe";
import { nodeInfo } from "../lib/nodes";
import type { SpecNode } from "../types";

/** The workflow as cards in a row: what starts it, then each step, with one plain sentence about what it does. */
export interface Guide { portrait: string; name: string; focusId: string | null; say: string }

/** `callouts` maps a node id to a plain sentence about a risk or warning. `guide` makes the companion point at one node. */
export function FlowGraph({ nodes, selectedId, onSelect, callouts, guide }: {
  nodes: SpecNode[]; selectedId?: string | null; onSelect?: (n: SpecNode) => void; callouts?: Record<string, string>; guide?: Guide }) {
  return (
    <ol className="flow" aria-label="Workflow steps">
      {nodes.map((n, i) => {
        const d = describeNode(n), Icon = nodeInfo(n.type).Icon, trigger = i === 0;
        return (
          <Fragment key={n.id}>
            <li className={`flow-item ${guide?.focusId === n.id ? "pointed" : ""}`}>
              {guide?.focusId === n.id && (
                <div className="point" role="note"><img src={guide.portrait} alt="" /><span><b>{guide.name}</b> {guide.say}</span></div>)}
              <button className={`fnode ${trigger ? "trigger" : ""} ${d.tone}`} aria-pressed={selectedId === n.id} onClick={() => onSelect?.(n)} disabled={!onSelect}>
                <span className="f-top"><span className="f-no">{trigger ? "Starts when" : `Step ${i}`}</span>
                  <span className={`f-status ${d.tone}`}>{d.tone === "ok" ? <><Check size={11} />Ready</> : <><CircleHelp size={11} />Needs you</>}</span></span>
                <span className="f-ico"><Icon size={20} /></span>
                <b>{d.title}</b>
                <span className="f-line">{d.line}</span>
                {d.needs.length > 0 && <span className="f-need">{d.needs[0]}</span>}
                {callouts?.[n.id] && <span className="f-call" role="note">{callouts[n.id]}</span>}
                {(n.risk?.sends_to_third_party || (n.approval && n.approval !== "none")) && (
                  <span className="f-tags">{n.risk?.sends_to_third_party && <span className="tag warn">Sends data out</span>}{n.approval && n.approval !== "none" && <span className="tag">Asks first</span>}</span>)}
              </button>
            </li>
            {i < nodes.length - 1 && <li className="flow-arrow" aria-hidden><ArrowRight size={16} /></li>}
          </Fragment>);
      })}
    </ol>);
}
