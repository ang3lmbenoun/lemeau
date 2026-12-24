export type Tone = "plain" | "bestie" | "funny" | "teacher" | "direct";
export type Emoji = "none" | "rare" | "subtle" | "lots";
export type Generation = "plain" | "genz" | "millennial" | "genx";
export type CompanionState = "idle" | "thinking" | "pointing" | "worried" | "celebrating";
export type SendPolicy = "ask_always" | "ask_first_time" | "never_ask";
export type ExplainDepth = "short" | "steps" | "full";

export interface Avatar { portrait: string; accent?: string }
export interface Companion { id?: string; name: string; tone: Tone; emoji: Emoji; generation: Generation; tone_notes: string | null; avatar: Avatar }
export interface Profile {
  preferred_name: string | null; work_summary: string | null; domain: string | null;
  pain_points: string[]; tools: string[]; first_goal: string | null;
  send_policy: SendPolicy; explain_depth: ExplainDepth; onboarded: boolean;
}
export interface ProfileResponse {
  profile: Profile; tech_level_declared: string | null; tech_level_observed: string | null;
  tech_level_effective: string; known_terms: string[]; version: number;
}
export type ProfileUpdate = Partial<Omit<Profile, "domain">> & {
  scenario_answer?: "a" | "b" | "c"; known_terms?: string[];
};
export interface Credential { ref: string; provider: string; account_label: string; status: string; expires_at: string | null }
export interface WorkflowRow { id: string; name: string; status: string; created_at: string }
export interface RunRow { id: string; workflow_id: string; status: string; error_code: string | null; created_at: string; plain?: string | null }
export interface Notice { id: string; workflow_id: string | null; run_id: string | null; title: string; body: string; action: "reconnect" | "edit" | "retry" | "wait" | "none"; app: string | null; created_at: string; read_at: string | null }
export interface ChatMessage { role: "user" | "assistant"; content: string }
export interface SpecNode { id: string; type: string; credential?: string | null; params?: Record<string, unknown>; approval?: string | null; risk?: { sends_to_third_party?: boolean } | null }
export interface WorkflowDetail {
  id: string; name: string; status: string; version: number; plain_summary: string | null;
  spec: { meta: { name: string; plain_summary?: string }; trigger: SpecNode; steps: SpecNode[] };
}
export interface NodeEntry { type: string; kind: "trigger" | "action" | "logic"; provider: string | null; effect: boolean; built: boolean }

export interface Proposal {
  ok: boolean; tries: number; plain_summary: string;
  spec: (WorkflowDetail["spec"] & Record<string, unknown>) | null;
  needs: { path: string; question: string }[]; problems: string[];
  issues: { code: string; path: string; message: string; severity: string }[];
}

export interface RehearsalReport {
  id?: string; status: "running" | "passed" | "failed" | "stalled"; headline: string;
  items: { step: string; ok: boolean; text: string }[]; problems?: string[]; checked?: number; nothing_sent?: boolean;
}
