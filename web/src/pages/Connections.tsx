import { useState } from "react";
import { ApiError, api, type LlmForm } from "../api";
import { cap, type Data } from "../lib/data";
import { AppMark, type MarkName } from "../lib/marks";

const PROVIDERS: { id: LlmForm["provider"]; name: string; mark: MarkName; keyHint: string }[] = [
  { id: "claude", name: "Claude", mark: "claude", keyHint: "Starts with sk-ant-" },
  { id: "chatgpt", name: "ChatGPT", mark: "chatgpt", keyHint: "Starts with sk-" },
  { id: "gemini", name: "Gemini", mark: "gemini", keyHint: "From Google AI Studio" },
  { id: "other", name: "Other", mark: "agent", keyHint: "Any service with an OpenAI-style API" },
];

/** Bring your own AI model. The key is sent once, stored encrypted, and never shown again. */
function AiModel({ onSaved }: { onSaved: () => void }) {
  const [prov, setProv] = useState<LlmForm["provider"]>("claude");
  const [key, setKey] = useState("");
  const [url, setUrl] = useState("");
  const [models, setModels] = useState<string[]>([]);
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const form = (): LlmForm => ({ provider: prov, api_key: key.trim(), model: model || null, base_url: prov === "other" ? url.trim() || null : null });
  const reset = (p: LlmForm["provider"]) => { setProv(p); setModels([]); setModel(""); setMsg(null); };

  async function go() {
    setBusy(true); setMsg(null);
    try {
      if (models.length === 0) {
        const r = await api.llmCheck(form());
        if (r.models.length === 0) { setMsg({ ok: false, text: "The key works but no models came back. Check the address." }); return; }
        setModels(r.models); setModel(r.models[0]); setMsg({ ok: true, text: "The key works. Pick a model, then save." });
      } else {
        await api.llmSave(form()); setKey(""); setModels([]); setMsg({ ok: true, text: "Saved. It is now available to the AI Agent Lem." }); onSaved();
      }
    } catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Couldn't check that key." }); }
    finally { setBusy(false); }
  }
  const cur = PROVIDERS.find((p) => p.id === prov)!;
  return (
    <section className="panel ai-conn" aria-label="Connect your own AI model">
      <h2 style={{ margin: "0 0 4px" }}>Connect your own AI model</h2>
      <p className="muted" style={{ margin: "0 0 12px" }}>The AI Agent Lem uses your key, so you pay your provider directly. Lemeau stores it encrypted and never shows it again.</p>
      <div className="prov-row" role="radiogroup" aria-label="Provider">
        {PROVIDERS.map((p) => (
          <button key={p.id} role="radio" aria-checked={prov === p.id} className={`prov ${prov === p.id ? "on" : ""}`} onClick={() => reset(p.id)}>
            <span className="lem-tile sm"><AppMark name={p.mark} size={18} /></span>{p.name}</button>))}
      </div>
      <label className="fld"><span>API key</span>
        <input type="password" autoComplete="off" value={key} placeholder="Paste your key" onChange={(e) => { setKey(e.target.value); setModels([]); setMsg(null); }} />
        <small>{cur.keyHint}</small></label>
      {prov === "other" && (<label className="fld"><span>Service address</span>
        <input value={url} placeholder="https://api.example.com/v1" onChange={(e) => { setUrl(e.target.value); setModels([]); }} /><small>Must be a public https address.</small></label>)}
      {models.length > 0 && (<label className="fld"><span>Model</span>
        <select value={model} onChange={(e) => setModel(e.target.value)}>{models.map((m) => <option key={m}>{m}</option>)}</select></label>)}
      <button className="btn primary" disabled={busy || key.trim().length < 8 || (prov === "other" && !url.trim())} onClick={go}>
        {busy ? "Working…" : models.length ? "Save" : "Check and save"}</button>
      {msg && <p role="status" className={msg.ok ? "ok-text" : "need"} style={{ margin: "10px 0 0" }}>{msg.text}</p>}
    </section>);
}

export function Connections({ data, refresh }: { data: Data; refresh?: () => void }) {
  return (
    <div>
      <div className="page-h"><h1>Connections</h1></div>
      {data.credentials.length === 0 ? <div className="panel muted">{data.loaded ? "No accounts connected." : "Loading…"}</div> : (
        <table className="table"><thead><tr><th>App</th><th>Account</th><th>Status</th></tr></thead><tbody>
          {data.credentials.map((c) => <tr key={c.ref}><td>{c.provider === "llm" ? "AI model" : cap(c.provider)}</td><td className="muted">{c.account_label}</td><td><span className={`tag ${c.status === "healthy" ? "ok" : "warn"}`}>{c.status}</span></td></tr>)}
        </tbody></table>)}
      <div style={{ height: 14 }} />
      <AiModel onSaved={() => refresh?.()} />
    </div>);
}
