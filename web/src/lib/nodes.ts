import { Bot, Database, GitBranch, Mail, MessageSquare, Sheet, Timer, Zap, type LucideIcon } from "lucide-react";

export interface NodeInfo { label: string; plain: string; Icon: LucideIcon }
const KNOWN: Record<string, NodeInfo> = {
  "gmail.new_message": { label: "New Gmail message", plain: "Starts when a matching email arrives", Icon: Mail },
  "schedule.cron": { label: "On a schedule", plain: "Starts at set times", Icon: Timer },
  "sheets.upsert_row": { label: "Add or update a sheet row", plain: "Keeps a Google Sheet up to date", Icon: Sheet },
  "slack.post_message": { label: "Post to Slack", plain: "Sends a message to a channel", Icon: MessageSquare },
  "ai.extract": { label: "Pull details out of text", plain: "Uses AI to read the email and fill fields", Icon: Bot },
  "flow.branch": { label: "Choose a path", plain: "Does different things depending on a condition", Icon: GitBranch },
  "postgres.query": { label: "Run a database query", plain: "Reads or writes your database", Icon: Database },
};
export const nodeInfo = (type: string): NodeInfo => KNOWN[type] ?? { label: type, plain: "", Icon: Zap };
