import type { ComponentType } from "react";
import { mark, type MarkName } from "./marks";

export interface NodeInfo { label: string; plain: string; Icon: ComponentType<{ size?: number }>; mark: MarkName }
const n = (label: string, plain: string, m: MarkName): NodeInfo => ({ label, plain, mark: m, Icon: mark(m) });
const KNOWN: Record<string, NodeInfo> = {
  "gmail.new_message": n("New Gmail message", "Starts when a matching email arrives", "gmail"),
  "schedule.cron": n("On a schedule", "Starts at set times", "clock"),
  "webhook.receive": n("A webhook is called", "Starts when another app sends data to Lemeau", "webhook"),
  "sheets.upsert_row": n("Add or update a sheet row", "Keeps a Google Sheet up to date", "sheets"),
  "slack.post_message": n("Post to Slack", "Sends a message to a channel", "slack"),
  "discord.post_message": n("Post to Discord", "Sends a message to a Discord channel", "discord"),
  "telegram.send_message": n("Message on Telegram", "Sends you a Telegram message", "telegram"),
  "notion.create_page": n("Add a Notion page", "Adds a page to a Notion database", "notion"),
  "airtable.upsert_record": n("Add or update an Airtable row", "Keeps an Airtable table up to date", "airtable"),
  "ai.extract": n("Pull details out of text", "Uses AI to read the email and fill fields", "ai"),
  "ai.agent": n("AI Agent", "Thinks and answers using your own AI model", "agent"),
  "flow.branch": n("Choose a path", "Does different things depending on a condition", "branch"),
  "postgres.query": n("Run a database query", "Reads or writes your database", "postgres"),
};
export const nodeInfo = (type: string): NodeInfo => KNOWN[type] ?? n(type, "", "bolt");
