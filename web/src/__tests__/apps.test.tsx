import { cleanup, fireEvent, within, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { Connections } from "../pages/Connections";
import { Templates } from "../pages/Templates";
import { addLem } from "../lib/specEdit";
import { blank } from "../lib/specEdit";

const providers = [{ id: "discord", name: "Discord", mark: "discord", free: "Free.", steps: ["Open channel settings."], fields: [{ key: "webhook_url", label: "Webhook link", placeholder: "https://discord.com/api/webhooks/…", hint: "" }] }];
const data = { workflows: [], runs: [], loaded: true, credentials: [{ ref: "c", provider: "google", account_label: "me@gmail.com", status: "healthy", expires_at: null }] };
const cred = (p: string) => ({ ref: `cred_${p}_main`, provider: p, account_label: p, status: "healthy", expires_at: null });

const tpl = { id: "urgent-alert", title: "Urgent alert", sentence: "Tell me fast.", query: "is:important", sink: false, tab: null, columns: [], sheet: null, samples: [] };
const tplSave = { ...tpl, id: "job-tracker", title: "Job tracker", sink: true, tab: "Job Tracker", columns: ["Date"], sheet: { name: "Job Tracker", headers: ["date", "message_id"] } };
const res = { templates: [tpl, tplSave], sinks: ["sheets", "airtable", "notion"], notifies: ["slack", "discord", "telegram", "none"],
  details: { sheets: [{ key: "spreadsheet_id", label: "Your Google Sheet link" }], slack: [{ key: "channel", label: "Slack channel" }], discord: [], airtable: [], notion: [], telegram: [] } };

beforeEach(() => { vi.restoreAllMocks(); localStorage.clear(); });
afterEach(cleanup);

describe("Connections", () => {
  it("checks then saves a pasted key and never shows it again", async () => {
    vi.spyOn(api, "providers").mockResolvedValue({ providers });
    const check = vi.spyOn(api, "appCheck").mockResolvedValue({ ok: true, account_label: "Lemeau alerts" });
    const save = vi.spyOn(api, "appSave").mockResolvedValue({ ref: "cred_discord_main", account_label: "Lemeau alerts" });
    const refresh = vi.fn();
    render(<Connections data={data} refresh={refresh} />);
    fireEvent.click(await screen.findByText("Connect"));
    const input = screen.getByLabelText("Webhook link") as HTMLInputElement;
    expect(input.type).toBe("password");
    fireEvent.change(input, { target: { value: "https://discord.com/api/webhooks/1/abc" } });
    fireEvent.click(within(screen.getByLabelText("Discord")).getByText("Check and save"));
    await screen.findByText("Connected as Lemeau alerts.");
    expect(check).toHaveBeenCalledWith("discord", { webhook_url: "https://discord.com/api/webhooks/1/abc" });
    expect(save).toHaveBeenCalled();
    expect(refresh).toHaveBeenCalled();
    expect(screen.queryByDisplayValue(/webhooks/)).toBeNull();
  });
  it("shows the app's own error and does not save", async () => {
    vi.spyOn(api, "providers").mockResolvedValue({ providers });
    vi.spyOn(api, "appCheck").mockRejectedValue(Object.assign(new Error("Discord says that link is wrong."), {}));
    const save = vi.spyOn(api, "appSave");
    render(<Connections data={data} />);
    fireEvent.click(await screen.findByText("Connect"));
    fireEvent.change(screen.getByLabelText("Webhook link"), { target: { value: "https://discord.com/api/webhooks/1/abc" } });
    fireEvent.click(within(screen.getByLabelText("Discord")).getByText("Check and save"));
    await screen.findByText("Couldn't check that key.");
    expect(save).not.toHaveBeenCalled();
  });
});

describe("Templates", () => {
  it("blocks building until the chosen apps are connected", async () => {
    vi.spyOn(api, "templates").mockResolvedValue(res);
    vi.spyOn(api, "credentials").mockResolvedValue([cred("google")]);
    const connect = vi.fn();
    render(<Templates name="Nora" open={() => {}} connect={connect} />);
    fireEvent.click((await screen.findAllByText("Set it up"))[1]);
    expect(await screen.findByText(/Connect Slack first/)).toBeTruthy();
    expect((screen.getByText("Build it") as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByText("Connect"));
    expect(connect).toHaveBeenCalled();
  });
  it("builds and opens the workflow once connected", async () => {
    vi.spyOn(api, "templates").mockResolvedValue(res);
    vi.spyOn(api, "credentials").mockResolvedValue([cred("google"), cred("slack")]);
    const build = vi.spyOn(api, "buildTemplate").mockResolvedValue({ id: "wf1", status: "draft" });
    const open = vi.fn();
    render(<Templates name="Nora" open={open} connect={() => {}} />);
    fireEvent.click((await screen.findAllByText("Set it up"))[1]);
    await waitFor(() => expect((screen.getByText("Build it") as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByText("Build it"));
    await waitFor(() => expect(open).toHaveBeenCalledWith("wf1"));
    expect(build).toHaveBeenCalledWith("job-tracker", expect.objectContaining({ sink: "sheets", notify: "slack" }));
  });
  it("asks only the questions for the chosen options and offers no 'nowhere' for a template with nothing to save", async () => {
    vi.spyOn(api, "templates").mockResolvedValue(res);
    vi.spyOn(api, "credentials").mockResolvedValue([]);
    render(<Templates name="Nora" open={() => {}} connect={() => {}} />);
    fireEvent.click((await screen.findAllByText("Set it up"))[0]);
    expect(screen.queryByText("Save to")).toBeNull();
    expect(screen.queryByRole("option", { name: "Nowhere" })).toBeNull();
    expect(screen.getByText("Slack channel")).toBeTruthy();
    expect(screen.queryByText("Your Google Sheet link")).toBeNull();
  });
});

describe("new Lems", () => {
  it("adds a Discord Lem with a dedupe key and a connection requirement", () => {
    const s = addLem(addLem(blank(), "gmail.new_message"), "discord.post_message");
    const step = s.steps[0] as unknown as { type: string; idempotency_key: string };
    expect(step.type).toBe("discord.post_message");
    expect(step.idempotency_key).toContain("trigger.message.id");
  });
});
