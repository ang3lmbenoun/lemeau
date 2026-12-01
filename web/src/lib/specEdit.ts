import { RETRY_POLICY, lemOf } from "./catalog";
import type { SpecNode, WorkflowDetail } from "../types";

export type Spec = WorkflowDetail["spec"] & { schema_version?: string; edges?: { from: string; to: string; when?: string | null }[]; ui?: unknown };

export const blank = (name = "My workflow"): Spec => ({ schema_version: "1.0", meta: { name, plain_summary: "" }, trigger: undefined as unknown as SpecNode, steps: [], edges: [] });

const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x));
const sentence = (s: Spec) => s.meta.plain_summary ?? "";

/** Gives a Lem an id that no other node uses: "slack_post", "slack_post_2"… */
export function uniqueId(spec: Spec, type: string): string {
  const base = type.split(".").pop()!.replace(/[^a-z0-9_]/gi, "_").toLowerCase();
  const used = new Set([spec.trigger?.id, ...spec.steps.map((s) => s.id)]);
  if (!used.has(base)) return base;
  for (let i = 2; ; i++) if (!used.has(`${base}_${i}`)) return `${base}_${i}`;
}

/** Edges for a straight line trigger -> step 1 -> step 2…, keeping any `when` a person set on an unchanged link. */
export function relink(spec: Spec): Spec {
  const ids = [spec.trigger?.id, ...spec.steps.map((s) => s.id)].filter(Boolean) as string[];
  const old = new Map((spec.edges ?? []).map((e) => [`${e.from}>${e.to}`, e.when]));
  const edges = ids.slice(1).map((to, i) => { const from = ids[i], when = old.get(`${from}>${to}`); return when ? { from, to, when } : { from, to }; });
  return { ...spec, edges };
}

export function addLem(spec: Spec, type: string): Spec {
  const lem = lemOf(type);
  if (!lem || !lem.built) return spec;
  const out = clone(spec);
  const id = uniqueId(out, type);
  if (lem.kind === "trigger") {
    out.trigger = { id, type, credential: null, params: clone(lem.defaults), event_key: type === "gmail.new_message" ? "{{ message.id }}" : "{{ run.id }}" } as SpecNode & { event_key: string };
  } else {
    const step: Record<string, unknown> = { id, type, credential: null, params: clone(lem.defaults) };
    if (lem.effect) {
      step.idempotency_key = `{{ run.workflow_version_id }}:{{ trigger.message.id }}:${id}`;
      step.retry = RETRY_POLICY; step.risk = { sends_to_third_party: type === "slack.post_message" };
    }
    out.steps.push(step as unknown as SpecNode);
  }
  return relink(out);
}

export function removeLem(spec: Spec, id: string): Spec {
  const out = clone(spec);
  if (out.trigger?.id === id) out.trigger = undefined as unknown as SpecNode;
  else out.steps = out.steps.filter((s) => s.id !== id);
  return relink(out);
}

/** Moves a step one place earlier (-1) or later (+1). The trigger always stays first. */
export function moveLem(spec: Spec, id: string, by: -1 | 1): Spec {
  const i = spec.steps.findIndex((s) => s.id === id), j = i + by;
  if (i < 0 || j < 0 || j >= spec.steps.length) return spec;
  const out = clone(spec);
  [out.steps[i], out.steps[j]] = [out.steps[j], out.steps[i]];
  return relink(out);
}

export function setParam(spec: Spec, id: string, key: string, value: unknown): Spec {
  const out = clone(spec);
  const n = out.trigger?.id === id ? out.trigger : out.steps.find((s) => s.id === id);
  if (n) n.params = { ...(n.params ?? {}), [key]: value };
  return out;
}

export function setCredential(spec: Spec, id: string, ref: string | null): Spec {
  const out = clone(spec);
  const n = out.trigger?.id === id ? out.trigger : out.steps.find((s) => s.id === id);
  if (n) n.credential = ref || null;
  return out;
}

export const nodesOf = (spec: Spec): SpecNode[] => [...(spec.trigger ? [spec.trigger] : []), ...spec.steps];

/** What stops a save: no start, no steps, a missing connection or an unanswered question. Plain words, one per problem. */
export function blockers(spec: Spec, label: (t: string) => string): string[] {
  const out: string[] = [];
  if (!spec.trigger) out.push("Add a Lem that starts the workflow.");
  if (spec.steps.length === 0) out.push("Add at least one more Lem after the start.");
  for (const n of nodesOf(spec)) {
    const lem = lemOf(n.type);
    if (lem?.provider && !n.credential) out.push(`${label(n.type)} needs a connection.`);
    if (JSON.stringify(n.params ?? {}).includes("<ASK:")) out.push(`${label(n.type)} still has a question to answer.`);
  }
  return out;
}

export { sentence };
