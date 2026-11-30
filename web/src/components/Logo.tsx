import { useId } from "react";

const TOP = "M3 5 C17 5 20 18 31 18 L43 18";
const BOT = "M3 31 C17 31 20 18 31 18 L43 18";

/** Adaptive path: two routes merge into one line that lands on a dot. With `animated`, light travels both routes and the dot answers. */
export function Mark({ size = 34, animated = false }: { size?: number; animated?: boolean }) {
  const id = useId();
  const g = `${id}-g`, top = `${id}-t`, bot = `${id}-b`;
  return (
    <svg className={`mark ${animated ? "mark-anim" : ""}`} width={size} height={size * 0.72} viewBox="0 0 50 36" fill="none" aria-hidden>
      <defs><linearGradient id={g} x1="3" y1="0" x2="45" y2="0" gradientUnits="userSpaceOnUse"><stop stopColor="#B7AEF5" /><stop offset=".55" stopColor="#7C6CF5" /><stop offset="1" stopColor="#5B43F5" /></linearGradient>
        <path id={top} d={TOP} /><path id={bot} d={BOT} /></defs>
      <path d={TOP} stroke={`url(#${g})`} strokeWidth="2.6" strokeLinecap="round" />
      <path d={BOT} stroke={`url(#${g})`} strokeWidth="2.6" strokeLinecap="round" />
      {animated && (<>
        <circle r="2" fill="#fff" stroke="#6C5CF2" strokeWidth="1"><animateMotion dur="3.2s" repeatCount="indefinite" keyPoints="0;1" keyTimes="0;1" calcMode="linear"><mpath href={`#${top}`} /></animateMotion></circle>
        <circle r="2" fill="#fff" stroke="#6C5CF2" strokeWidth="1"><animateMotion dur="3.2s" begin="1.1s" repeatCount="indefinite"><mpath href={`#${bot}`} /></animateMotion></circle>
      </>)}
      <circle className="end-dot" cx="46.5" cy="18" r="3.4" fill="#5B43F5" />
    </svg>
  );
}

export function Logo({ small = false, animated = false }: { small?: boolean; animated?: boolean }) {
  return <span className={`logo ${small ? "sm" : ""}`}><Mark size={small ? 30 : 46} animated={animated} /><span className="word">Lemeau</span></span>;
}
