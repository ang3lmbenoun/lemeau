import { api } from "../api";
import { useList } from "./useList";

export function Workflows() {
  const { rows, error } = useList(api.workflows);
  return (
    <div className="panel"><h2 className="display" style={{ fontSize: 28 }}>Workflows</h2>
      {rows === null && <p className="muted">Loading…</p>}
      {error && <p className="error">{error}</p>}
      {rows?.length === 0 && !error && <p className="muted">No workflows yet. Tell your companion what you'd like off your plate.</p>}
      {rows?.map((w) => <div className="row" key={w.id}><div className="grow"><b>{w.name}</b><span className="muted">{new Date(w.created_at).toLocaleDateString()}</span></div><span className="tag">{w.status}</span></div>)}
    </div>);
}
