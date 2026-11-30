import type { ProfileUpdate } from "./types";

export type Answer = string | string[];
export interface Question {
  id: string;
  ask: (name: string) => string;
  kind: "text" | "choice" | "multi";
  options?: { value: string; label: string }[];
  allowOther?: boolean;
  toUpdate: (a: Answer) => ProfileUpdate;
}

const list = (s: string) => s.split(/[\n,;]+/).map((x) => x.trim()).filter(Boolean).slice(0, 10);
const text = (a: Answer) => (Array.isArray(a) ? a.join(", ") : a).trim();

export const QUESTIONS: Question[] = [
  { id: "name", kind: "text", ask: () => "What should I call you?", toUpdate: (a) => ({ preferred_name: text(a).slice(0, 60) }) },
  { id: "work", kind: "text", ask: (n) => `Nice to meet you, ${n}. What do you do all day? A sentence is plenty.`, toUpdate: (a) => ({ work_summary: text(a).slice(0, 500) }) },
  { id: "pain", kind: "text", ask: () => "What takes up time you wish you didn't spend on?", toUpdate: (a) => ({ pain_points: list(text(a)).map((x) => x.slice(0, 120)) }) },
  {
    id: "scenario", kind: "choice",
    ask: () => "A spreadsheet you rely on stops updating. What would you do?",
    options: [
      { value: "a", label: "Ask someone" },
      { value: "b", label: "Open settings and look around" },
      { value: "c", label: "Check the logs or the connection myself" },
    ],
    toUpdate: (a) => ({ scenario_answer: text(a) as "a" | "b" | "c" }),
  },
  {
    id: "terms", kind: "multi", ask: () => "Which of these words do you already know?",
    options: ["spreadsheet", "API", "webhook", "JSON", "SQL", "OAuth", "cron"].map((w) => ({ value: w.toLowerCase(), label: w })),
    toUpdate: (a) => ({ known_terms: Array.isArray(a) ? a : list(a) }),
  },
  {
    id: "tools", kind: "multi", ask: () => "Which tools do you use?", allowOther: true,
    options: ["Gmail", "Google Sheets", "Slack", "Excel", "Notion", "Airtable", "Shopify", "QuickBooks"].map((w) => ({ value: w.toLowerCase().replace(/\s+/g, "_"), label: w })),
    toUpdate: (a) => ({ tools: (Array.isArray(a) ? a : list(a)).map((x) => x.slice(0, 40)).slice(0, 20) }),
  },
  { id: "goal", kind: "text", ask: () => "What's the first thing you'd like off your plate?", toUpdate: (a) => ({ first_goal: text(a).slice(0, 200) }) },
  {
    id: "send", kind: "choice", ask: () => "When I'd send something to a customer or coworker for you, should I ask first?",
    options: [
      { value: "ask_always", label: "Always ask me" },
      { value: "ask_first_time", label: "First time only" },
      { value: "never_ask", label: "Never ask" },
    ],
    toUpdate: (a) => ({ send_policy: text(a) as "ask_always" | "ask_first_time" | "never_ask" }),
  },
  {
    id: "depth", kind: "choice", ask: () => "How much detail do you want when something goes wrong?",
    options: [
      { value: "short", label: "Short" },
      { value: "steps", label: "Steps" },
      { value: "full", label: "Full reason" },
    ],
    toUpdate: (a) => ({ explain_depth: text(a) as "short" | "steps" | "full" }),
  },
];

export const answerLabel = (q: Question, a: Answer): string =>
  Array.isArray(a)
    ? a.map((v) => q.options?.find((o) => o.value === v)?.label ?? v).join(", ")
    : (q.options?.find((o) => o.value === a)?.label ?? a);
