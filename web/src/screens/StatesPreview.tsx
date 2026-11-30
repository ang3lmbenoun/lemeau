import { CompanionAvatar } from "../components/CompanionAvatar";
import type { CompanionState } from "../types";

const STATES: CompanionState[] = ["idle", "thinking", "pointing", "worried", "celebrating"];

export function StatesPreview() {
  return (
    <div className="center-page"><div className="card" style={{ width: "min(900px,100%)" }}>
      <h1 className="display" style={{ fontSize: 34 }}>Companion states</h1>
      <p className="muted">The five states the companion can show. Open this page with <code>#states</code>.</p>
      <div className="states-grid">
        {STATES.map((s) => (<figure key={s}><CompanionAvatar avatar={{ portrait: "ava_01" }} state={s} size={110} name="Ava" /><figcaption>{s}</figcaption></figure>))}
      </div>
    </div></div>
  );
}
