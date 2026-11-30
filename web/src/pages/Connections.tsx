import { cap, type Data } from "../lib/data";

export function Connections({ data }: { data: Data }) {
  return (
    <div>
      <div className="page-h"><h1>Connections</h1></div>
      {data.credentials.length === 0 ? <div className="panel muted">{data.loaded ? "No accounts connected." : "Loading…"}</div> : (
        <table className="table"><thead><tr><th>App</th><th>Account</th><th>Status</th></tr></thead><tbody>
          {data.credentials.map((c) => <tr key={c.ref}><td>{cap(c.provider)}</td><td className="muted">{c.account_label}</td><td><span className={`tag ${c.status === "healthy" ? "ok" : "warn"}`}>{c.status}</span></td></tr>)}
        </tbody></table>)}
    </div>);
}
