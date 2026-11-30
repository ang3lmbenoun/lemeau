import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Credential, RunRow, WorkflowRow } from "../types";

export interface Data { workflows: WorkflowRow[]; runs: RunRow[]; credentials: Credential[]; loaded: boolean }
export interface Attention { id: string; kind: "warn" | "danger"; title: string; detail: string; target: "connections" | "automations" | "operations" }

export function useData(): Data & { refresh: () => void } {
  const [d, setD] = useState<Data>({ workflows: [], runs: [], credentials: [], loaded: false });
  const refresh = useCallback(() => {
    Promise.all([api.workflows().catch(() => []), api.runs().catch(() => []), api.credentials().catch(() => [])])
      .then(([workflows, runs, credentials]) => setD({ workflows, runs, credentials, loaded: true }));
  }, []);
  useEffect(refresh, [refresh]);
  return { ...d, refresh };
}

/** What needs the person's eyes. Google expiry dates are not shown: Lemeau computes them for Testing mode, which no longer applies once published. */
export function needsAttention(d: Data): Attention[] {
  const out: Attention[] = [];
  for (const c of d.credentials) {
    if (c.status !== "healthy") out.push({ id: `c-${c.ref}`, kind: "warn", title: `${cap(c.provider)} connection needs attention`, detail: "Reconnect to avoid interruptions.", target: "connections" });
  }
  for (const w of d.workflows) {
    if (w.status === "error") out.push({ id: `w-${w.id}`, kind: "danger", title: `${w.name} has an error`, detail: "Open it to see what happened.", target: "automations" });
  }
  const failed = d.runs.filter((r) => r.status === "failed");
  if (failed.length) out.push({ id: "runs-failed", kind: "danger", title: `${failed.length} failed run${failed.length > 1 ? "s" : ""}`, detail: "Check Operations for the reason.", target: "operations" });
  const waiting = d.runs.filter((r) => r.status === "needs_user");
  if (waiting.length) out.push({ id: "runs-wait", kind: "warn", title: `${waiting.length} run${waiting.length > 1 ? "s" : ""} waiting for you`, detail: "They need a decision or a reconnect.", target: "operations" });
  return out;
}

export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
export const ago = (iso: string) => {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`;
};
