import { useState } from "react";
import { api, ApiError } from "../api";
import { CompanionAvatar } from "../components/CompanionAvatar";
import { ACCENTS, PORTRAITS, defaultName, portraitUrl } from "../portraits";
import { EMOJIS, GENERATIONS, TONES, sample } from "../tones";
import type { Companion, Emoji, Generation, Tone } from "../types";

const DEFAULT: Companion = { name: "Ava", tone: "plain", emoji: "none", generation: "plain", tone_notes: null, avatar: { portrait: "ava_01", accent: ACCENTS[0] } };

export function Builder({ initial, onSaved, onCancel }: { initial?: Companion | null; onSaved: (c: Companion) => void; onCancel?: () => void }) {
  const [c, setC] = useState<Companion>(initial ?? DEFAULT);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const name = c.name.trim();

  async function save() {
    setBusy(true); setError("");
    try { onSaved(await api.putCompanion({ ...c, name, tone_notes: c.tone_notes?.trim() || null })); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Could not save."); }
    finally { setBusy(false); }
  }

  return (
    <div className="center-page">
      <div className="card builder">
        <section>
          <h1 className="display" style={{ fontSize: 34 }}>{initial ? "Change your companion" : "Meet your companion"}</h1>
          <p className="muted" style={{ margin: "6px 0 18px" }}>Pick a look, a name and a voice. You can change all of it later.</p>
          <div className="field"><label id="look">Look</label>
            <div className="portrait-grid" role="radiogroup" aria-labelledby="look">
              {PORTRAITS.map((p) => (
                <button key={p.id} type="button" role="radio" aria-checked={c.avatar.portrait === p.id} aria-label={p.label}
                  className="portrait-opt" onClick={() => setC({ ...c, name: !c.name.trim() || c.name.trim() === defaultName(c.avatar.portrait) ? p.name : c.name, avatar: { ...c.avatar, portrait: p.id } })}>
                  <img src={portraitUrl(p.id)} alt="" /><span className="pname">{p.name}</span>
                </button>))}
            </div></div>
          <div className="field"><label id="accent">Accent color</label>
            <div className="swatches" role="radiogroup" aria-labelledby="accent">
              {ACCENTS.map((a) => (
                <button key={a} type="button" role="radio" aria-checked={c.avatar.accent === a} aria-label={`Accent ${a}`}
                  className="swatch" style={{ background: a }} onClick={() => setC({ ...c, avatar: { ...c.avatar, accent: a } })} />))}
            </div></div>
        </section>
        <section>
          <div style={{ display: "flex", gap: 16, alignItems: "center", marginBottom: 18 }}>
            <CompanionAvatar avatar={c.avatar} size={104} name={name || "Your companion"} />
            <div><div className="display" style={{ fontSize: 30 }}>{name || "…"}</div><div className="muted">Your operations partner</div></div>
          </div>
          <div className="field"><label htmlFor="cname">Name</label>
            <input id="cname" maxLength={24} value={c.name} onChange={(e) => setC({ ...c, name: e.target.value })} />
            <span className="hint">Up to 24 characters.</span></div>
          <div className="field"><label id="voice">Personality</label>
            <div className="tone-grid" role="radiogroup" aria-labelledby="voice">
              {TONES.map((t) => (
                <button key={t.id} type="button" role="radio" aria-checked={c.tone === t.id} className="tone-card" onClick={() => setC({ ...c, tone: t.id as Tone })}>
                  <b>{t.label}</b><div className="muted">{t.hint}</div>
                </button>))}
            </div></div>
          <div className="field"><label id="gen">Generation</label>
            <div className="pills" role="radiogroup" aria-labelledby="gen">
              {GENERATIONS.map((g) => <button key={g.id} type="button" role="radio" aria-checked={c.generation === g.id} onClick={() => setC({ ...c, generation: g.id as Generation })}>{g.label}</button>)}
            </div>
            <span className="hint">Changes the slang and how casual the wording is.</span></div>
          <div className="field"><label id="emo">Emojis</label>
            <div className="pills" role="radiogroup" aria-labelledby="emo">
              {EMOJIS.map((m) => <button key={m.id} type="button" role="radio" aria-checked={c.emoji === m.id} onClick={() => setC({ ...c, emoji: m.id as Emoji })}>{m.label}</button>)}
            </div></div>
          <div className="voice-sample" aria-live="polite"><small>Sample greeting</small>{sample(name, c.tone, c.generation, c.emoji)}</div>
          <div className="field"><label htmlFor="notes">Style notes (optional)</label>
            <textarea id="notes" rows={2} maxLength={300} placeholder="For example: never use exclamation marks"
              value={c.tone_notes ?? ""} onChange={(e) => setC({ ...c, tone_notes: e.target.value })} />
            <span className="hint">Style only. These never change what {name || "your companion"} is allowed to do.</span></div>
          {error && <p className="error" role="alert">{error}</p>}
          <div style={{ display: "flex", gap: 10 }}>
            <button className="btn primary" disabled={busy || !name} onClick={save}>{initial ? "Save changes" : `Meet ${name || "her"}`}</button>
            {onCancel && <button className="btn" onClick={onCancel}>Cancel</button>}
          </div>
        </section>
      </div>
    </div>
  );
}
