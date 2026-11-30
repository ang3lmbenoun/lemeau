import { ago, type Data } from "../lib/data";
import { nodeInfo } from "../lib/nodes";

export function Automations({ data, open }: { data: Data; open: (id: string) => void }) {
  return (
    <div>
      <div className="page-h"><h1>Automations</h1></div>
      {data.workflows.length === 0 ? <div className="panel muted">{data.loaded ? "No workflows yet. Describe one on the Overview page." : "Loading…"}</div> : (
        <table className="table"><thead><tr><th>Name</th><th>Status</th><th>Created</th></tr></thead><tbody>
          {data.workflows.map((w) => (
            <tr key={w.id} className="click" onClick={() => open(w.id)}><td>{w.name}</td>
              <td><span className={`tag ${w.status === "active" ? "ok" : w.status === "error" ? "bad" : "warn"}`}>{w.status}</span></td><td>{ago(w.created_at)}</td></tr>))}
        </tbody></table>)}
      <span hidden>{nodeInfo("x").label}</span>
    </div>);
}
