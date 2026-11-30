import { useId } from "react";

export function Mark({ size = 34 }: { size?: number }) {
  const id = useId();
  return (
    <svg className="mark" width={size} height={size * 0.72} viewBox="0 0 50 36" fill="none" aria-hidden>
      <defs><linearGradient id={id} x1="0" y1="0" x2="50" y2="36"><stop stopColor="#8F84EE" /><stop offset="1" stopColor="#5B43F5" /></linearGradient></defs>
      <path d="M25 18c-4-6-8-11-14-11C6 7 3 12 3 18s3 11 8 11c6 0 10-5 14-11Zm0 0c4 6 8 11 14 11 5 0 8-5 8-11S44 7 39 7c-6 0-10 5-14 11Z"
        stroke={`url(#${id})`} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="40" cy="5" r="3.6" fill="#5B43F5" />
    </svg>
  );
}

export function Logo({ variant = "serif", small = false }: { variant?: "serif" | "script"; small?: boolean }) {
  return <span className={`logo ${variant} ${small ? "sm" : ""}`}><Mark size={small ? 30 : 38} /><span className="word">Lemeau</span></span>;
}
