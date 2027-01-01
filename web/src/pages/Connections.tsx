import { useEffect, useState } from "react";
import { ApiError, api, type AppProvider, type LlmForm } from "../api";
import type { Data } from "../lib/data";
import type { Credential } from "../types";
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

const MARKS: Record<string, MarkName> = { google: "google", slack: "slack", discord: "discord", telegram: "telegram", notion: "notion", airtable: "airtable", llm: "agent" };

/** One app you connect by pasting a key. The key is checked against the app first, stored encrypted, and never shown again. */
function AppCard({ p, cred, onSaved }: { p: AppProvider; cred?: Credential; onSaved: () => void }) {
  const [open, setOpen] = useState(false);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const ready = p.fields.every((f) => (vals[f.key] ?? "").trim().length > 5);
  async function go() {
    setBusy(true); setMsg(null);
    const v = Object.fromEntries(Object.entries(vals).map(([k, x]) => [k, x.trim()]));
    try {
      await api.appCheck(p.id, v);
      const r = await api.appSave(p.id, v);
      setVals({}); setMsg({ ok: true, text: `Connected as ${r.account_label}.` }); setOpen(false); onSaved();
    } catch (e) { setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Couldn't check that key." }); }
    finally { setBusy(false); }
  }
  const good = cred?.status === "healthy";
  return (
    <section className="panel app-conn" aria-label={p.name}>
      <div className="app-conn-h">
        <span className="lem-tile sm"><AppMark name={MARKS[p.id] ?? "bolt"} size={18} /></span>
        <div style={{ flex: 1, minWidth: 0 }}><b>{p.name}</b>
          <small className="muted" style={{ display: "block" }}>{cred ? cred.account_label || "Connected" : p.free}</small></div>
        {cred && <span className={`tag ${good ? "ok" : "warn"}`}>{good ? "connected" : "needs attention"}</span>}
        <button className="btn sm" aria-expanded={open} onClick={() => setOpen(!open)}>{cred ? "Replace key" : "Connect"}</button>
      </div>
      {open && (<div className="app-conn-b">
        <ol className="tpl-steps" style={{ margin: "8px 0" }}>{p.steps.map((s, i) => <li key={i}><span>{s}</span></li>)}</ol>
        {p.fields.map((f) => (
          <label className="fld" key={f.key}><span>{f.label}</span>
            <input type="password" autoComplete="off" value={vals[f.key] ?? ""} placeholder={f.placeholder || "Paste it here"} onChange={(e) => { setVals({ ...vals, [f.key]: e.target.value }); setMsg(null); }} />
            {f.hint && <small>{f.hint}</small>}</label>))}
        <button className="btn primary" disabled={busy || !ready} onClick={go}>{busy ? "Checking…" : "Check and save"}</button>
      </div>)}
      {msg && <p role="status" className={msg.ok ? "ok-text" : "need"} style={{ margin: "8px 0 0" }}>{msg.text}</p>}
    </section>);
}

export function Connections({ data, refresh }: { data: Data; refresh?: () => void }) {
  const [providers, setProviders] = useState<AppProvider[]>([]);
  useEffect(() => { api.providers().then((r) => setProviders(r.providers)).catch(() => setProviders([])); }, []);
  const by = (id: string) => data.credentials.find((c) => c.provider === id);
  const google = by("google"), llm = by("llm");
  return (
    <div>
      <div className="page-h"><h1>Connections</h1></div>
      <p className="muted" style={{ marginTop: 0 }}>Paste a key once. Lemeau checks it, stores it encrypted, and never shows it again.</p>
      <section className="panel app-conn" aria-label="Google">
        <div className="app-conn-h">
          <span className="lem-tile sm"><AppMark name="google" size={18} /></span>
          <div style={{ flex: 1 }}><b>Google</b><small className="muted" style={{ display: "block" }}>{google ? google.account_label : "Gmail and Google Sheets. Set up in the server settings for now."}</small></div>
          {google && <span className={`tag ${google.status === "healthy" ? "ok" : "warn"}`}>{google.status === "healthy" ? "connected" : "needs attention"}</span>}
        </div>
      </section>
      {providers.map((p) => <AppCard key={p.id} p={p} cred={by(p.id)} onSaved={() => refresh?.()} />)}
      {llm && <p className="muted" style={{ margin: "6px 0" }}>AI model: {llm.account_label}</p>}
      <div style={{ height: 14 }} />
      <AiModel onSaved={() => refresh?.()} />
    </div>);
}
