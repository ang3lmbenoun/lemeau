import { api } from "../api";
import { useList } from "./useList";

export function Dashboard({ name, go }: { name: string; go: (p: string) => void }) {
  const wf = useList(api.workflows), runs = useList(api.runs), cx = useList(api.credentials);
  const failed = runs.rows?.filter((r) => r.status === "failed").length ?? 0;
  return (
    <div>
      <h1 className="page-title display">Good to see you, {name}</h1>
      <p className="lede muted">Here is where things stand.</p>
      <div className="grid2" style={{ marginTop: 18 }}>
        <button className="panel" onClick={() => go("workflows")} style={{ textAlign: "left" }}><div className="muted">Workflows</div><div className="display" style={{ fontSize: 36 }}>{wf.rows?.length ?? "…"}</div></button>
        <button className="panel" onClick={() => go("runs")} style={{ textAlign: "left" }}><div className="muted">Runs needing a look</div><div className="display" style={{ fontSize: 36 }}>{runs.rows ? failed : "…"}</div></button>
        <button className="panel" onClick={() => go("connections")} style={{ textAlign: "left" }}><div className="muted">Connected accounts</div><div className="display" style={{ fontSize: 36 }}>{cx.rows?.length ?? "…"}</div></button>
      </div>
      <div className="canvas-preview"><b>Canvas</b><div className="muted">Build workflows visually. Arrives in Phase 3.</div>
        <div className="nodes"><div className="node"><b>Trigger</b><small>When something happens</small></div><span className="arrow">→</span><div className="node"><b>Step</b><small>Do something</small></div><span className="arrow">→</span><div className="node"><b>Done</b><small>Tell me</small></div></div></div>
    </div>);
}
