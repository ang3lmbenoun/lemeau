import { ago, type Data } from "../lib/data";

const cls = (s: string) => (s === "succeeded" ? "ok" : s === "failed" ? "bad" : "warn");
export function Operations({ data, open }: { data: Data; open: (id: string) => void }) {
  const name = (id: string) => data.workflows.find((w) => w.id === id)?.name ?? "Workflow";
  return (
    <div>
      <div className="page-h"><h1>Operations</h1></div>
      {data.runs.length === 0 ? <div className="panel muted">{data.loaded ? "Nothing has run yet." : "Loading…"}</div> : (
        <table className="table"><thead><tr><th>Workflow</th><th>Status</th><th>Reason</th><th>When</th></tr></thead><tbody>
          {data.runs.map((r) => (
            <tr key={r.id} className="click" onClick={() => open(r.workflow_id)}><td>{name(r.workflow_id)}</td><td><span className={`tag ${cls(r.status)}`}>{r.status}</span></td>
              <td className="muted">{r.error_code ?? ""}</td><td>{ago(r.created_at)}</td></tr>))}
        </tbody></table>)}
    </div>);
}
