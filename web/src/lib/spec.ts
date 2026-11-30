import type { Proposal } from "../types";

/** Sets a value at a path like "steps[1].params.channel" on a copy of the object. */
export function setPath<T>(obj: T, path: string, value: unknown): T {
  const copy = JSON.parse(JSON.stringify(obj));
  const keys = path.replace(/\[(\d+)\]/g, ".$1").split(".").filter(Boolean);
  let cur: any = copy;
  for (let i = 0; i < keys.length - 1; i++) { if (cur[keys[i]] == null) return copy; cur = cur[keys[i]]; }
  cur[keys[keys.length - 1]] = value;
  return copy;
}

/** Turns what the person typed into what the workflow needs: a sheet link becomes its id, a channel gets its #. */
export function cleanAnswer(path: string, raw: string): string {
  const v = raw.trim();
  if (path.endsWith("spreadsheet_id")) return v.match(/\/spreadsheets\/d\/([A-Za-z0-9_-]+)/)?.[1] ?? v;
  if (path.endsWith(".channel")) {
    if (/^[#@]/.test(v) || /^C[A-Z0-9]{8,}$/.test(v)) return v;       // already a channel name or a Slack id
    return /^[A-Za-z0-9_-]+$/.test(v) ? `#${v}` : v;
  }
  return v;
}

export function applyAnswers(spec: NonNullable<Proposal["spec"]>, answers: Record<string, string>) {
  let out = spec;
  for (const [path, raw] of Object.entries(answers)) if (raw.trim()) out = setPath(out, path, cleanAnswer(path, raw));
  return out;
}
