/** Tiny synthesized "zoop" for placing a Lem. No audio files. Muted by the toggle or by reduced-motion. */
const KEY = "lemeau.sound";
let ctx: AudioContext | null = null;
export const soundOn = (): boolean => { try { return localStorage.getItem(KEY) !== "off"; } catch { return true; } };
export const setSound = (on: boolean) => { try { localStorage.setItem(KEY, on ? "on" : "off"); } catch { /* private mode */ } };
const quiet = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

export function zap() {
  if (!soundOn() || quiet()) return;
  try {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    ctx = ctx ?? new AC();
    if (ctx.state === "suspended") void ctx.resume();
    const t = ctx.currentTime;
    const out = ctx.createGain(); out.gain.setValueAtTime(0.0001, t);
    out.gain.exponentialRampToValueAtTime(0.05, t + 0.012); out.gain.exponentialRampToValueAtTime(0.0001, t + 0.28);
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.setValueAtTime(5200, t); lp.frequency.exponentialRampToValueAtTime(900, t + 0.26);
    out.connect(ctx.destination); lp.connect(out);
    const o = ctx.createOscillator(); o.type = "sawtooth";
    o.frequency.setValueAtTime(1500, t); o.frequency.exponentialRampToValueAtTime(240, t + 0.22);
    const o2 = ctx.createOscillator(); o2.type = "sine";
    o2.frequency.setValueAtTime(2300, t); o2.frequency.exponentialRampToValueAtTime(520, t + 0.14);
    o.connect(lp); o2.connect(lp);
    o.start(t); o2.start(t); o.stop(t + 0.3); o2.stop(t + 0.3);
  } catch { /* audio is a nicety, never an error */ }
}
