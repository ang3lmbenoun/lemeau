import { AlertTriangle, MousePointer2, Sparkles } from "lucide-react";
import type { CSSProperties } from "react";
import { portraitUrl } from "../portraits";
import type { Avatar, CompanionState } from "../types";

const LABELS: Record<CompanionState, string> = {
  idle: "ready", thinking: "thinking", pointing: "pointing something out", worried: "something needs attention", celebrating: "celebrating",
};

export function CompanionAvatar({ avatar, state = "idle", size = 96, name = "Your companion", tall = false }:
  { avatar: Avatar; state?: CompanionState; size?: number; name?: string; tall?: boolean }) {
  const style = { "--size": `${size}px`, "--h": `${tall ? Math.round(size * 1.18) : size}px`, "--ring": avatar.accent ?? "var(--primary)" } as CSSProperties;
  return (
    <div className="avatar" data-state={state} style={style} role="img" aria-label={`${name}, ${LABELS[state]}`}>
      <img className="photo" src={portraitUrl(avatar.portrait)} alt="" />
      <span className="ring" />
      <span className="badge" aria-hidden>
        {state === "thinking" && <span className="dots"><i /><i /><i /></span>}
        {state === "pointing" && <MousePointer2 size={14} />}
        {state === "worried" && <AlertTriangle size={14} />}
        {state === "celebrating" && <Sparkles size={14} />}
      </span>
    </div>
  );
}
