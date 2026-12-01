import type { MarkName } from "./marks";

/** The Lems a person can add by hand. `built` false shows up as "Coming later". `defaults` fill a new Lem so it is valid as soon as it is placed. */
export interface Field { key: string; label: string; hint?: string; long?: boolean; placeholder?: string }
export interface Lem {
  type: string; kind: "trigger" | "action" | "logic"; label: string; plain: string; mark: MarkName;
  provider: "google" | "slack" | "llm" | null; built: boolean; keywords: string; fields: Field[];
  defaults: Record<string, unknown>; effect?: boolean;
}

const RETRY = { max: 5, backoff: "exp_jitter", base_s: 2, honor_retry_after: true };
export const RETRY_POLICY = RETRY;

export const CATALOG: Lem[] = [
  { type: "gmail.new_message", kind: "trigger", label: "New Gmail message", plain: "Starts when a matching email arrives", mark: "gmail", provider: "google", built: true,
    keywords: "email mail inbox gmail message start trigger",
    fields: [{ key: "query", label: "Which emails?", hint: "Same search as in Gmail, for example: label:jobs is:unread", placeholder: "is:unread" }],
    defaults: { query: "is:unread" } },
  { type: "schedule.cron", kind: "trigger", label: "On a schedule", plain: "Starts at set times", mark: "clock", provider: null, built: true,
    keywords: "schedule time daily weekly cron every hour start trigger",
    fields: [{ key: "cron", label: "When?", hint: "Five-part schedule. 0 9 * * * means every day at 9:00.", placeholder: "0 9 * * *" }],
    defaults: { cron: "0 9 * * *" } },
  { type: "webhook.receive", kind: "trigger", label: "A webhook is called", plain: "Starts when another app sends data to Lemeau", mark: "webhook", provider: null, built: false,
    keywords: "webhook http api call start trigger", fields: [], defaults: {} },
  { type: "ai.extract", kind: "action", label: "Pull details out of text", plain: "Uses AI to read text and fill fields", mark: "ai", provider: null, built: true,
    keywords: "ai extract read parse details fields claude gemini",
    fields: [
      { key: "input", label: "Text to read", hint: "Usually the email: {{ trigger.message.snippet }}", long: true },
      { key: "schema", label: "Fields to pull out", hint: "One per line, like company, role, status", long: true }],
    defaults: { input: "{{ trigger.message.snippet }}", schema: { company: "string", role: "string", status: "string" } } },
  { type: "ai.agent", kind: "action", label: "AI Agent", plain: "Thinks and answers using your own AI model", mark: "agent", provider: "llm", built: true,
    keywords: "ai agent llm claude chatgpt gemini openai write summarize decide think model",
    fields: [
      { key: "instructions", label: "What should it do?", hint: "Plain words, like: Write a two-line summary and say if it is urgent.", long: true },
      { key: "input", label: "What should it look at?", hint: "Usually: {{ trigger.message.snippet }}", long: true }],
    defaults: { instructions: "Summarize this in two short sentences.", input: "{{ trigger.message.snippet }}" } },
  { type: "sheets.upsert_row", kind: "action", label: "Add or update a sheet row", plain: "Keeps a Google Sheet up to date", mark: "sheets", provider: "google", built: true, effect: true,
    keywords: "sheet sheets google spreadsheet row save log add update",
    fields: [
      { key: "spreadsheet_id", label: "Sheet link or id", hint: "Paste the link of your Google Sheet." },
      { key: "range", label: "Tab and range", placeholder: "Sheet1!A:E" },
      { key: "key_column", label: "Column that identifies a row", placeholder: "A" },
      { key: "key", label: "Value that identifies a row", placeholder: "{{ trigger.message.id }}" },
      { key: "values", label: "Row values", hint: "One per line, in column order.", long: true }],
    defaults: { spreadsheet_id: "<ASK: Which Google Sheet? Paste its link.>", range: "Sheet1!A:E", key_column: "A", key: "{{ trigger.message.id }}", values: ["{{ trigger.message.subject }}", "{{ trigger.message.sender }}"] } },
  { type: "slack.post_message", kind: "action", label: "Post to Slack", plain: "Sends a message to a channel", mark: "slack", provider: "slack", built: true, effect: true,
    keywords: "slack message post notify channel tell ping",
    fields: [
      { key: "channel", label: "Channel", placeholder: "#alerts" },
      { key: "text", label: "Message", long: true, placeholder: "New email: {{ trigger.message.subject }}" }],
    defaults: { channel: "<ASK: Which Slack channel?>", text: "New email: {{ trigger.message.subject }}" } },
  { type: "flow.branch", kind: "logic", label: "Choose a path", plain: "Does different things depending on a condition", mark: "branch", provider: null, built: false,
    keywords: "branch if condition path choose split", fields: [], defaults: {} },
  { type: "postgres.query", kind: "action", label: "Run a database query", plain: "Reads or writes your database", mark: "postgres", provider: null, built: false,
    keywords: "database postgres sql query", fields: [], defaults: {} },
];

export const lemOf = (type: string): Lem | undefined => CATALOG.find((l) => l.type === type);

export function search(q: string, kind?: Lem["kind"]): Lem[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  return CATALOG.filter((l) => (!kind || l.kind === kind) && words.every((w) => `${l.label} ${l.plain} ${l.keywords}`.toLowerCase().includes(w)));
}
