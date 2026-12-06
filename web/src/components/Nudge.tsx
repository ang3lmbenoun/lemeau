import { X } from "lucide-react";

/** A small companion bubble. Anchored by its parent (position: relative); one at a time, always dismissible. */
export function Nudge({ portrait, name, text, action, onAct, onClose, floating = false }: {
  portrait: string; name: string; text: string; action?: string; onAct?: () => void; onClose: () => void; floating?: boolean }) {
  return (
    <div className={`nudge ${floating ? "floating" : ""}`} role="status" aria-live="polite">
      <img src={portrait} alt="" />
      <div className="nudge-b"><b>{name}</b><p>{text}</p>
        {action && onAct && <button className="btn sm" onClick={onAct}>{action}</button>}</div>
      <button className="nudge-x" aria-label="Dismiss" onClick={onClose}><X size={13} /></button>
    </div>);
}
