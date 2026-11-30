import { api } from "../api";
import { useList } from "./useList";

export function Connections() {
  const { rows, error } = useList(api.credentials);
  return (
    <div className="panel"><h2 className="display" style={{ fontSize: 28 }}>Connections</h2>
      {rows === null && <p className="muted">Loading…</p>}
      {error && <p className="error">{error}</p>}
      {rows?.length === 0 && !error && <p className="muted">No accounts connected.</p>}
      {rows?.map((c) => <div className="row" key={c.ref}><div className="grow"><b>{c.provider}</b><span className="muted">{c.account_label}</span></div><span className={`tag ${c.status === "healthy" ? "ok" : "warn"}`}>{c.status}</span></div>)}
    </div>);
}
