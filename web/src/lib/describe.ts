import type { SpecNode } from "../types";

export const ASK = "<ASK:";
export interface Described { title: string; line: string; needs: string[]; tone: "ok" | "warn" }

function asks(v: unknown, out: string[] = []): string[] {
  if (typeof v === "string") { if (v.includes(ASK)) out.push(v.replace(/^[^]*?<ASK:\s*/, "").replace(/>[^]*$/, "").trim()); }
  else if (Array.isArray(v)) v.forEach((x) => asks(x, out));
  else if (v && typeof v === "object") Object.values(v as object).forEach((x) => asks(x, out));
  return out;
}
const real = (v: unknown): string | null => (typeof v === "string" && v && !v.includes(ASK) ? v : null);
const fieldNames = (schema: unknown): string[] => (schema && typeof schema === "object" ? Object.keys(schema as object) : []);
const list = (xs: string[]) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);

/** A plain-words description of one node: what it is called, what it does, and what is still missing. */
export function describeNode(n: SpecNode): Described {
  const p = (n.params ?? {}) as Record<string, unknown>;
  const needs = asks(n.params);
  let title = n.type, line = "";
  switch (n.type) {
    case "gmail.new_message": {
      title = "A new email arrives";
      const q = real(p.query);
      line = q ? `Watches your inbox for emails matching: ${q}` : "Watches your inbox for the emails you care about.";
      break; }
    case "schedule.cron": title = "On a schedule"; line = real(p.cron) ? `Starts on this schedule: ${p.cron}` : "Starts at set times."; break;
    case "ai.extract": {
      title = "Read the details";
      const f = fieldNames(p.schema);
      line = f.length ? `Reads the email and pulls out the ${list(f)}.` : "Reads the email and pulls out the details.";
      break; }
    case "sheets.upsert_row":
      title = "Save to your sheet";
      line = real(p.spreadsheet_id) ? "Adds a row to your sheet, or updates it if it's already there." : "Adds a row to your Google Sheet, or updates it if it's already there.";
      break;
    case "slack.post_message": {
      title = "Tell you in Slack";
      const c = real(p.channel);
      line = c ? `Posts a short note in ${c}.` : "Posts a short note in a Slack channel.";
      break; }
    case "discord.post_message": title = "Tell you in Discord"; line = "Posts a short note in your Discord channel."; break;
    case "telegram.send_message": title = "Message you on Telegram"; line = "Sends you a short Telegram message."; break;
    case "notion.create_page": title = "Save to Notion"; line = "Adds a page to your Notion database."; break;
    case "airtable.upsert_record": title = "Save to Airtable"; line = "Adds a row to your Airtable table, or updates it if it's already there."; break;
    case "ai.agent": title = "AI Agent"; line = real(p.instructions) ? `Asks your AI model: ${String(p.instructions).slice(0, 90)}` : "Asks your own AI model to think and answer."; break;
    case "webhook.receive": title = "A webhook is called"; line = "Starts when another app sends data to Lemeau."; break;
    case "flow.branch": title = "Choose a path"; line = "Does different things depending on a condition."; break;
    case "postgres.query": title = "Run a database query"; line = "Reads or writes your database."; break;
    default: line = "";
  }
  return { title, line, needs, tone: needs.length ? "warn" : "ok" };
}
