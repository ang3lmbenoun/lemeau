import { api } from "../api";
import { useList } from "./useList";

const cls = (s: string) => (s === "succeeded" ? "ok" : s === "failed" ? "bad" : "warn");
export function Runs() {
  const { rows, error } = useList(api.runs);
  return (
    <div className="panel"><h2 className="display" style={{ fontSize: 28 }}>Runs</h2>
      {rows === null && <p className="muted">Loading…</p>}
      {error && <p className="error">{error}</p>}
      {rows?.length === 0 && !error && <p className="muted">Nothing has run yet.</p>}
      {rows?.map((r) => <div className="row" key={r.id}><div className="grow"><b>{new Date(r.created_at).toLocaleString()}</b>{r.error_code && <span className="muted">{r.error_code}</span>}</div><span className={`tag ${cls(r.status)}`}>{r.status}</span></div>)}
    </div>);
}
