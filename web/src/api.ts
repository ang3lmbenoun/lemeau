import { SSEParser, type SSEEvent } from "./sse";
import type { ChatMessage, Companion, Credential, NodeEntry, Notice, ProfileResponse, ProfileUpdate, Proposal, RehearsalReport, RunRow, WorkflowDetail, WorkflowRow } from "./types";

export interface LlmForm { provider: "claude" | "chatgpt" | "gemini" | "other"; api_key: string; model?: string | null; base_url?: string | null }

export interface AppProvider { id: string; name: string; mark: string; free: string; steps: string[]; fields: { key: string; label: string; placeholder: string; hint: string }[] }
export interface Detail { key: string; label: string; hint?: string; placeholder?: string }
export interface TemplateInfo { id: string; title: string; sentence: string; query: string; sink: boolean; tab: string | null; columns: string[]; sheet: { name: string; headers: string[] } | null; samples: { subject: string; snippet: string }[] }
export interface TemplatesResponse { templates: TemplateInfo[]; details: Record<string, Detail[]>; sinks: string[]; notifies: string[] }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

async function toError(r: Response): Promise<ApiError> {
  let body: any = {};
  try { body = await r.json(); } catch { /* not json */ }
  const d = body?.detail ?? body;
  if (Array.isArray(d)) return new ApiError(r.status, "invalid", d.map((x: any) => x.msg).join("; "));
  if (Array.isArray(d?.issues)) return new ApiError(r.status, d.code ?? "spec.rejected", d.issues.filter((i: any) => i.severity === "error").map((i: any) => i.message).join(" "));
  return new ApiError(r.status, d?.code ?? `http.${r.status}`, d?.message ?? "Something went wrong.");
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const r = await fetch(`/api${path}`, { credentials: "same-origin", headers: { "Content-Type": "application/json" }, ...init });
  if (!r.ok) throw await toError(r);
  return r.json() as Promise<T>;
}
const body = (v: unknown) => JSON.stringify(v);

export const api = {
  me: () => call<{ id: string; email: string; guest: boolean; guest_expires_at: string | null }>("/auth/me"),
  authConfig: () => call<{ demo: boolean; signup: boolean }>("/auth/config"),
  guest: () => call<{ user: { id: string; email: string } }>("/auth/guest", { method: "POST" }),
  deleteMe: (confirm: string) => call<{ ok: boolean }>("/auth/me", { method: "DELETE", body: body({ confirm }) }),
  feedback: (message: string, page: string) => call<{ ok: boolean }>("/feedback", { method: "POST", body: body({ message, page }) }),
  login: (email: string, password: string) => call<{ user: { id: string; email: string } }>("/auth/login", { method: "POST", body: body({ email, password }) }),
  register: (email: string, password: string) => call<{ user: { id: string; email: string } }>("/auth/register", { method: "POST", body: body({ email, password }) }),
  logout: () => call<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  getCompanion: () => call<Companion>("/companion"),
  putCompanion: (c: Companion) => call<Companion>("/companion", { method: "PUT", body: body({ name: c.name, tone: c.tone, emoji: c.emoji, generation: c.generation, tone_notes: c.tone_notes, avatar: c.avatar }) }),
  getProfile: () => call<ProfileResponse>("/profile"),
  patchProfile: (u: ProfileUpdate) => call<ProfileResponse>("/profile", { method: "PATCH", body: body(u) }),
  history: (thread = "main") => call<{ messages: ChatMessage[] }>(`/chat/history?thread_id=${encodeURIComponent(thread)}`),
  threads: () => call<{ threads: { id: string; title: string; last_at: string; count: number }[] }>("/chat/threads"),
  credentials: () => call<Credential[]>("/credentials"),
  workflows: () => call<WorkflowRow[]>("/workflows"),
  runs: () => call<RunRow[]>("/runs"),
  workflow: (id: string) => call<WorkflowDetail>(`/workflows/${id}`),
  nodes: () => call<NodeEntry[]>("/nodes"),
  propose: (message: string) => call<Proposal>("/brain/propose", { method: "POST", body: body({ message }) }),
  templates: () => call<TemplatesResponse>("/brain/templates"),
  buildTemplate: (id: string, answers: Record<string, string>) => call<{ id: string; status: string }>(`/brain/templates/${id}/build`, { method: "POST", body: body({ answers }) }),
  providers: () => call<{ providers: AppProvider[] }>("/connections/providers"),
  appCheck: (provider: string, values: Record<string, string>) => call<{ ok: boolean; account_label: string }>(`/connections/${provider}/check`, { method: "POST", body: body({ values }) }),
  appSave: (provider: string, values: Record<string, string>) => call<{ ref: string; account_label: string }>(`/connections/${provider}`, { method: "POST", body: body({ values }) }),
  getDraft: () => call<{ draft: { message: string; proposal: Proposal; answers: Record<string, string> } | null }>("/brain/draft"),
  putDraft: (d: { message: string; proposal: Proposal; answers: Record<string, string> }) => call<{ ok: boolean }>("/brain/draft", { method: "PUT", body: body(d) }),
  clearDraft: () => call<{ ok: boolean }>("/brain/draft", { method: "DELETE" }),
  rehearse: (id: string, payloads?: Record<string, unknown>[]) => call<{ rehearsal_id: string }>(`/workflows/${id}/rehearse`, { method: "POST", body: body(payloads ? { payloads } : {}) }),
  sampleEmails: (id: string) => call<{ samples: Record<string, unknown>[] }>(`/workflows/${id}/sample-emails`),
  rehearsal: (id: string) => call<RehearsalReport>(`/workflows/${id}/rehearsal`),
  activate: (id: string) => call<{ id: string; status: string }>(`/workflows/${id}/activate`, { method: "POST" }),
  updateWorkflow: (id: string, spec: unknown) => call<{ id: string; version: number }>(`/workflows/${id}`, { method: "PUT", body: body(spec) }),
  fix: (spec: unknown, focus: string | null, note: string) => call<Proposal>("/brain/fix", { method: "POST", body: body({ spec, focus, note: note || null }) }),
  llmCheck: (b: LlmForm) => call<{ ok: boolean; models: string[] }>("/connections/llm/check", { method: "POST", body: body(b) }),
  llmSave: (b: LlmForm) => call<{ ref: string; provider: string; account_label: string; status: string }>("/connections/llm", { method: "POST", body: body(b) }),
  notifications: () => call<{ items: Notice[]; unread: number; email_enabled: boolean }>("/notifications"),
  readNotice: (id: string) => call<{ ok: boolean }>(`/notifications/${id}/read`, { method: "POST" }),
  readAllNotices: () => call<{ ok: boolean }>("/notifications/read-all", { method: "POST" }),
  createWorkflow: (spec: unknown) => call<{ id: string; status: string }>("/workflows", { method: "POST", body: body(spec) }),
};

/** Sends one chat message and reports each server event. Resolves when the stream ends. */
export async function streamChat(message: string, onEvent: (e: SSEEvent) => void, thread = "main", signal?: AbortSignal): Promise<void> {
  const r = await fetch("/api/chat", {
    method: "POST", credentials: "same-origin", signal,
    headers: { "Content-Type": "application/json" }, body: body({ message, thread_id: thread }),
  });
  if (!r.ok || !r.body) throw await toError(r);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  const parser = new SSEParser();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parser.push(dec.decode(value, { stream: true })).forEach(onEvent);
  }
}
