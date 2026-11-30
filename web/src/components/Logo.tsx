import { useId } from "react";

const LOOP = "M25 18c-4-6-8-11-14-11C6 7 3 12 3 18s3 11 8 11c6 0 10-5 14-11Zm0 0c4 6 8 11 14 11 5 0 8-5 8-11S44 7 39 7c-6 0-10 5-14 11Z";

/** The infinity-loop mark. With `animated`, the loop draws itself and a dot travels along it. */
export function Mark({ size = 34, animated = false }: { size?: number; animated?: boolean }) {
  const id = useId();
  const path = `${id}-p`;
  return (
    <svg className={`mark ${animated ? "mark-anim" : ""}`} width={size} height={size * 0.72} viewBox="0 0 50 36" fill="none" aria-hidden>
      <defs><linearGradient id={id} x1="0" y1="0" x2="50" y2="36"><stop stopColor="#8F84EE" /><stop offset="1" stopColor="#5B43F5" /></linearGradient>
        <path id={path} d={LOOP} /></defs>
      <path className="loop" d={LOOP} stroke={`url(#${id})`} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" pathLength={100} />
      {animated
        ? <circle r="3.4" fill="#5B43F5"><animateMotion dur="6s" repeatCount="indefinite" rotate="auto"><mpath href={`#${path}`} /></animateMotion></circle>
        : <circle cx="40" cy="5" r="3.6" fill="#5B43F5" />}
    </svg>
  );
}

export function Logo({ small = false, animated = false }: { small?: boolean; animated?: boolean }) {
  return <span className={`logo ${small ? "sm" : ""}`}><Mark size={small ? 28 : 40} animated={animated} /><span className="word">Lemeau</span></span>;
}
