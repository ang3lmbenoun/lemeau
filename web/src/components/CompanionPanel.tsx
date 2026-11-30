import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, History, ChevronDown, ChevronUp, HelpCircle, Info, MoreHorizontal, Palette, PanelLeft, PanelRight, Pencil, SendHorizontal, SquarePen, SlidersHorizontal, X } from "lucide-react";
import { ago, type Attention, type Data } from "../lib/data";
import { api, streamChat } from "../api";
import { QUESTIONS, answerLabel, type Answer } from "../onboarding";
import { portraitUrl } from "../portraits";
import type { ChatMessage, Companion, CompanionState, ProfileResponse } from "../types";
import { CompanionAvatar } from "./CompanionAvatar";

interface Msg extends ChatMessage { id: number; at: string; error?: boolean }
const now = () => new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
let seq = 0;
const CHIPS = ["What can you do?", "What is a trigger?", "Help me plan my first automation"];

export function CompanionPanel({ companion, profile, onProfile, onEdit, inputRef, outbox, clearOutbox, data, attention, go, onHide, side, onSide }: {
  companion: Companion; profile: ProfileResponse; onProfile: (p: ProfileResponse) => void;
  onEdit: () => void; inputRef: React.RefObject<HTMLInputElement>;
  outbox: string | null; clearOutbox: () => void; data: Data; attention: Attention[]; go: (p: string) => void;
  onHide: () => void; side: "left" | "right"; onSide: () => void;
}) {
  const name = companion.name;
  const onboarding = !profile.profile.onboarded;
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [state, setState] = useState<CompanionState>("idle");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [menu, setMenu] = useState(false);
  const [help, setHelp] = useState(false);
  const [step, setStep] = useState(0);
  const [aiOk, setAiOk] = useState(true);
  const [tab, setTab] = useState<"ava" | "activity" | "insights">("ava");
  const log = useRef<HTMLDivElement>(null);
  const [pin, setPin] = useState<boolean | null>(null);
  const [cleared, setCleared] = useState(0);
  const loaded = useRef(false);
  const [thread, setThread] = useState(() => { try { return localStorage.getItem("lemeau.thread") || "main"; } catch { return "main"; } });
  const [past, setPast] = useState<{ id: string; title: string; last_at: string }[] | null>(null);
  const greeting = onboarding ? `Hi, I'm ${name}. I'll ask a few quick questions so I can explain things your way. You can skip any of them.` : `Hi ${profile.profile.preferred_name ?? "there"}. What would you like to work on?`;
  const openThread = (id: string) => {
    if (id === thread) { setPast(null); return; }
    try { localStorage.setItem("lemeau.thread", id); } catch { /* ignore */ }
    setThread(id); setCleared(0); setPast(null); setMsgs([]); loaded.current = false;
  };
  const newChat = () => { if (!busy) openThread("t" + Date.now().toString(36)); };
  const showPast = async () => { if (past) { setPast(null); return; } try { setPast((await api.threads()).threads); } catch { setPast([]); } };

  const push = useCallback((m: Omit<Msg, "id" | "at">) => setMsgs((x) => [...x, { ...m, id: ++seq, at: now() }]), []);
  // Scroll only the message list. scrollIntoView would also scroll the panel and push the header out of sight.
  const expanded = pin ?? msgs.length <= 1;
  const shown = msgs.slice(cleared);
  const hidden = 0;
  const visible = shown.slice(hidden);
  useEffect(() => { const el = log.current; if (el) el.scrollTop = el.scrollHeight; }, [msgs, step, tab, expanded]);

  // this chat's history, or the greeting for an empty one
  useEffect(() => {
    if (loaded.current) return;
    loaded.current = true;
    api.history(thread).then(({ messages }) => {
      if (messages.length) setMsgs(messages.map((m) => ({ ...m, id: ++seq, at: "" })));
      else push({ role: "assistant", content: greeting });
    }).catch(() => push({ role: "assistant", content: `Hi, I'm ${name}.` }));
  }, [thread, name, greeting, push]);

  useEffect(() => { if (state === "worried") { const t = setTimeout(() => setState("idle"), 6000); return () => clearTimeout(t); } }, [state]);

  async function send(text: string) {
    const t = text.trim();
    if (!t || busy) return;
    setBusy(true); setDraft(""); setState("thinking");
    push({ role: "user", content: t });
    const id = ++seq;
    setMsgs((x) => [...x, { id, role: "assistant", content: "", at: now() }]);
    const patch = (fn: (m: Msg) => Msg) => setMsgs((x) => x.map((m) => (m.id === id ? fn(m) : m)));
    try {
      await streamChat(t, (e) => {
        if (e.event === "token") patch((m) => ({ ...m, content: m.content + e.data.text }));
        if (e.event === "done") { setState("idle"); setAiOk(true); }
        if (e.event === "error") { patch((m) => ({ ...m, content: `I couldn't answer just now. ${e.data.message}`, error: true })); setState("worried"); setAiOk(false); }
      }, thread);
    } catch (err: any) {
      patch((m) => ({ ...m, content: `I couldn't reach the server. ${err?.message ?? ""}`, error: true })); setState("worried"); setAiOk(false);
    } finally { setBusy(false); }
  }

  async function answer(a: Answer | null) {
    const q = QUESTIONS[step];
    if (a !== null && (Array.isArray(a) ? a.length : a.trim())) {
      push({ role: "user", content: answerLabel(q, a) });
      try { onProfile(await api.patchProfile(q.toUpdate(a))); } catch { /* the next patch retries the same fields */ }
    } else push({ role: "user", content: "Skip" });
    const next = step + 1;
    if (next < QUESTIONS.length) { setStep(next); return; }
    await finishOnboarding();
  }

  async function finishOnboarding() {
    try { onProfile(await api.patchProfile({ onboarded: true })); } catch { /* shown again next time */ }
    setState("celebrating"); setTimeout(() => setState("idle"), 4500);
    const n = profile.profile.preferred_name;
    push({ role: "assistant", content: `All set${n ? `, ${n}` : ""}. Ask me anything, or tell me the first thing you'd like off your plate.` });
  }

  async function explain(kind: "simpler" | "detail") {
    try { onProfile(await api.patchProfile({ explain_depth: kind === "simpler" ? "short" : "full" })); } catch { /* ignore */ }
    send(kind === "simpler" ? "Explain that more simply." : "Give me more detail on that.");
  }

  useEffect(() => { if (outbox && !busy && !onboarding) { setTab("ava"); const t = outbox; clearOutbox(); void send(t); } /* eslint-disable-next-line */ }, [outbox]);

  const q = onboarding ? QUESTIONS[step] : null;
  const lastAssistant = [...msgs].reverse().find((m) => m.role === "assistant" && !m.error && m.content);
  const showChips = !onboarding && msgs.length <= 1 && !busy;
  const active = data.workflows.filter((w) => w.status === "active").length;
  const review = attention.length;
  const top = attention[0];

  return (
    <aside className="cpanel" aria-label={`${name}, your companion`}>
      <div className="cbox">
        <div className="ctabs" role="tablist">
          {([["ava", name], ["activity", "Activity"], ["insights", "Insights"]] as const).map(([id, label]) => (
            <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>{label}</button>))}
          <div className="ctools">
            <button aria-label="New chat" title="New chat" onClick={newChat}><SquarePen size={16} /></button>
            <button aria-label="Past chats" title="Past chats" aria-expanded={!!past} onClick={showPast}><History size={16} /></button>
            <button aria-label={`Move ${name} to the ${side === "right" ? "left" : "right"}`} title={`Move to the ${side === "right" ? "left" : "right"}`} onClick={onSide}>{side === "right" ? <PanelLeft size={16} /> : <PanelRight size={16} />}</button>
            <button aria-label="Companion menu" aria-expanded={menu} onClick={() => setMenu(!menu)}><MoreHorizontal size={16} /></button>
            <button aria-label={`Hide ${name}`} title="Hide (Ctrl+J)" onClick={onHide}><X size={16} /></button>
          </div>
          {menu && (
            <div className="menu" role="menu">
              <button role="menuitem" onClick={() => { setMenu(false); onEdit(); }}><Palette size={15} />Change appearance</button>
              <button role="menuitem" onClick={() => { setMenu(false); onEdit(); }}><Pencil size={15} />Rename companion</button>
              <button role="menuitem" onClick={() => { setMenu(false); onEdit(); }}><SlidersHorizontal size={15} />Voice and personality</button>
              <button role="menuitem" onClick={() => { setMenu(false); setHelp(!help); setTab("ava"); }}><HelpCircle size={15} />Help and support</button>
            </div>)}
        </div>

        {tab === "activity" && (
          <div className="pane">{data.runs.length === 0 ? <span className="muted">Nothing has run yet.</span> : data.runs.slice(0, 12).map((r) => (
            <div key={r.id} style={{ display: "flex", gap: 8, alignItems: "center" }}><span className={`dotc ${r.status === "succeeded" ? "" : r.status === "failed" ? "bad" : "warn"}`} />
              <span style={{ flex: 1 }}>{data.workflows.find((w) => w.id === r.workflow_id)?.name ?? "Workflow"}</span><span className="muted">{ago(r.created_at)}</span></div>))}</div>)}
        {tab === "insights" && <div className="pane"><span className="muted">Suggestions based on how your workflows run will show up here. Planned for Phase 4.</span></div>}

        {tab === "ava" && (<>
          <div className={`chead ${expanded ? "" : "compact"}`}>
            <CompanionAvatar avatar={companion.avatar} state={state} size={expanded ? 108 : 44} tall={expanded} name={name} />
            <div style={{ minWidth: 0, flex: 1 }}>
              <h2>{name}</h2>
              {expanded && <div className="role">AI Operations Partner</div>}
              <div className="health"><span className={`dotc ${aiOk ? "" : "warn"}`} />{aiOk ? `Watching ${active} workflow${active === 1 ? "" : "s"}` : "Having trouble answering"}{!expanded && review > 0 && <span className="tag warn" style={{ marginLeft: 6 }}>{review} to review</span>}</div>
              {expanded && <div className="stats"><div><small>Healthy</small><b>{active}</b></div><div><small>Needs review</small><b>{review}</b></div></div>}
            </div>
            <button className="icon-btn chev" aria-label={expanded ? "Show a smaller header" : "Show the full profile"} aria-expanded={expanded} onClick={() => setPin(!expanded)}>{expanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}</button>
          </div>
          {expanded && top && (
            <div className="alert"><span className="ico warn"><AlertTriangle size={15} /></span>
              <div><b>{top.title}</b><small>{top.detail}</small></div><button className="btn sm" onClick={() => go(top.target)}>Look</button></div>)}

          <div className="chat">
          <div className="messages" role="log" aria-live="polite" ref={log}>
            {past && (
              <div className="panel" style={{ fontSize: 12.5, display: "grid", gap: 4 }}>
                <b>Past chats</b>
                {past.length === 0 && <span className="muted">No earlier chats yet.</span>}
                {past.map((t) => (
                  <button key={t.id} className="btn link" style={{ textAlign: "left" }} aria-current={t.id === thread} onClick={() => openThread(t.id)}>
                    {t.title} <span className="muted">· {ago(t.last_at)}</span></button>))}
              </div>)}
            <span className="day">Today</span>
            {help && <div className="panel" style={{ fontSize: 12.5 }}><b>What {name} can do today</b><br />Answer questions, explain automation words in your language, and remember how you like things explained. Building workflows from a sentence comes in Phase 3.</div>}
            {visible.map((m) => (
              <div key={m.id} className={`msg ${m.role}`}>
                {m.role === "assistant" && <img className="mini" src={portraitUrl(companion.avatar.portrait)} alt="" />}
                <div>
                  <div className={`bubble ${m.error ? "err" : ""}`}>{m.content || (busy && m.role === "assistant" ? <span className="typing" aria-label={`${name} is typing`}><i /><i /><i /></span> : "")}</div>
                  {m.at && <span className="time">{m.role === "assistant" ? `${name} · ` : ""}{m.at}</span>}
                  {m === lastAssistant && !busy && !onboarding && msgs.length > 2 && (
                    <div className="tools"><button onClick={() => explain("simpler")}>Explain simpler</button><button onClick={() => explain("detail")}>Give me the details</button></div>)}
                </div>
              </div>))}
            {q && !busy && <QuestionBox key={q.id} question={q} who={profile.profile.preferred_name ?? "there"} onAnswer={answer} onSkipAll={finishOnboarding} />}
          </div>

          {showChips && <div className="chips">{CHIPS.map((c) => <button key={c} className="chip" onClick={() => send(c)}>{c}</button>)}</div>}
          </div>
          <div className="dock">
          <form className="composer" onSubmit={(e) => { e.preventDefault(); send(draft); }}>
            <input ref={inputRef} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={onboarding ? "Answer above, or ask me something" : `Ask ${name} anything…`} aria-label={`Message ${name}`} disabled={busy} />
            <button className="send" aria-label="Send" disabled={busy || !draft.trim()}><SendHorizontal size={15} /></button>
          </form>
          <div className="foot"><Info size={12} />{name} can explain and answer questions. Building workflows arrives in Phase 3.</div>
          </div>
        </>)}
      </div>
    </aside>
  );
}

function QuestionBox({ question: q, who, onAnswer, onSkipAll }: { question: (typeof QUESTIONS)[number]; who: string; onAnswer: (a: Answer | null) => void; onSkipAll: () => void }) {
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const toggle = (v: string) => setPicked((p) => (p.includes(v) ? p.filter((x) => x !== v) : [...p, v]));
  return (
    <div className="msg">
      <div className="ask-box" role="group" aria-label={q.ask(who)}>
        <div style={{ color: "var(--ink)" }}>{q.ask(who)}</div>
        {q.kind === "text" && (
          <form className="row2" onSubmit={(e) => { e.preventDefault(); onAnswer(text); }}>
            <input type="text" autoFocus value={text} onChange={(e) => setText(e.target.value)} aria-label="Your answer" />
            <button className="btn primary" disabled={!text.trim()}>Next</button></form>)}
        {q.kind === "choice" && <div className="opts">{q.options!.map((o) => <button key={o.value} className="chip" onClick={() => onAnswer(o.value)}>{o.label}</button>)}</div>}
        {q.kind === "multi" && (<>
          <div className="opts">{q.options!.map((o) => <button key={o.value} className="chip" aria-pressed={picked.includes(o.value)} onClick={() => toggle(o.value)}>{o.label}</button>)}</div>
          {q.allowOther && <input type="text" placeholder="Anything else? Separate with commas" value={other} onChange={(e) => setOther(e.target.value)} style={{ border: "1px solid var(--line)", borderRadius: 10, padding: "8px 10px" }} />}
          <div className="row2"><button className="btn primary" onClick={() => onAnswer([...picked, ...other.split(",").map((x) => x.trim()).filter(Boolean)])}>Next</button></div></>)}
        <div className="row2" style={{ justifyContent: "space-between" }}>
          <button className="btn link" onClick={() => onAnswer(null)}>Skip</button>
          <button className="btn link" onClick={onSkipAll}>Skip the rest</button>
        </div>
      </div></div>
  );
}
