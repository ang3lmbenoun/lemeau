import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { describeNode } from "../lib/describe";
import { applyAnswers, cleanAnswer, setPath } from "../lib/spec";
import { Build } from "../pages/Build";

const spec: any = {
  meta: { name: "Job tracker", plain_summary: "Adds job emails to your sheet and tells you in Slack." },
  trigger: { id: "t", type: "gmail.new_message", params: { query: "<ASK: which words show up in your job emails?>" } },
  steps: [
    { id: "extract", type: "ai.extract", params: { schema: { company: "string", role: "string", status: "string" } } },
    { id: "sheet", type: "sheets.upsert_row", params: { spreadsheet_id: "<ASK: the link to your Google Sheet>" } },
    { id: "slack", type: "slack.post_message", params: { channel: "<ASK: which Slack channel?>" } },
  ],
};
const needs = [
  { path: "trigger.params.query", question: "which words show up in your job emails?" },
  { path: "steps[1].params.spreadsheet_id", question: "the link to your Google Sheet" },
  { path: "steps[2].params.channel", question: "which Slack channel?" },
];
afterEach(() => vi.restoreAllMocks());

describe("spec helpers", () => {
  it("sets values by path on a copy", () => {
    const out: any = setPath(spec, "steps[2].params.channel", "#jobs");
    expect(out.steps[2].params.channel).toBe("#jobs");
    expect(spec.steps[2].params.channel).toContain("<ASK:");
  });
  it("turns a sheet link into its id and a channel word into #channel", () => {
    expect(cleanAnswer("steps[1].params.spreadsheet_id", "https://docs.google.com/spreadsheets/d/1AbC-d_9/edit#gid=0")).toBe("1AbC-d_9");
    expect(cleanAnswer("steps[2].params.channel", "job-search")).toBe("#job-search");
    expect(cleanAnswer("steps[2].params.channel", "#job-search")).toBe("#job-search");
  });
  it("applies only non-empty answers", () => {
    const out: any = applyAnswers(spec, { "trigger.params.query": "subject:application", "steps[2].params.channel": "  " });
    expect(out.trigger.params.query).toBe("subject:application");
    expect(out.steps[2].params.channel).toContain("<ASK:");
  });
});

describe("describeNode", () => {
  it("says what each step does in plain words and what is missing", () => {
    expect(describeNode(spec.steps[0]).line).toBe("Reads the email and pulls out the company, role and status.");
    expect(describeNode(spec.steps[0]).tone).toBe("ok");
    const t = describeNode(spec.trigger);
    expect(t.tone).toBe("warn");
    expect(t.needs[0]).toBe("which words show up in your job emails?");
    expect(describeNode({ ...spec.steps[2], params: { channel: "#jobs" } }).line).toBe("Posts a short note in #jobs.");
  });
});

describe("Build screen", () => {
  it("builds a proposal, asks the open questions, and saves a draft only when all are answered", async () => {
    vi.spyOn(api, "propose").mockResolvedValue({ ok: true, tries: 1, plain_summary: "x", spec, needs, problems: [], issues: [] });
    const save = vi.spyOn(api, "createWorkflow").mockResolvedValue({ id: "wf1", status: "draft" });
    const open = vi.fn();
    render(<Build name="Ava" open={open} go={() => {}} />);
    fireEvent.change(screen.getByLabelText("Describe the workflow"), { target: { value: "track my job emails" } });
    fireEvent.click(screen.getByText("Build"));
    await screen.findByText("Ava needs 3 answers");
    expect(screen.getAllByText("Needs you").length).toBe(3);
    expect(screen.getByText("Read the details")).toBeTruthy();
    fireEvent.click(screen.getByText("Save as draft"));
    expect(await screen.findByText(/Answer each question first/)).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText(/Which words show up/), { target: { value: "subject:application" } });
    fireEvent.change(screen.getByLabelText(/link to your Google Sheet/), { target: { value: "https://docs.google.com/spreadsheets/d/SHEET123/edit" } });
    fireEvent.change(screen.getByLabelText(/Which Slack channel/), { target: { value: "job-search" } });
    expect(screen.queryAllByText("Needs you").length).toBe(0);
    fireEvent.click(screen.getByText("Save as draft"));
    await screen.findByText("Saved as a draft");
    const sent: any = save.mock.calls[0][0];
    expect(sent.steps[1].params.spreadsheet_id).toBe("SHEET123");
    expect(sent.steps[2].params.channel).toBe("#job-search");
    fireEvent.click(screen.getByText("Open workflow"));
    await waitFor(() => expect(open).toHaveBeenCalledWith("wf1"));
  });

  it("says plainly when it could not build the workflow", async () => {
    vi.spyOn(api, "propose").mockResolvedValue({ ok: false, tries: 3, plain_summary: "", spec: null, needs: [], problems: ["nosuchstep is not a step"], issues: [] });
    render(<Build name="Ava" open={() => {}} go={() => {}} />);
    fireEvent.change(screen.getByLabelText("Describe the workflow"), { target: { value: "do something odd" } });
    fireEvent.click(screen.getByText("Build"));
    expect(await screen.findByText("I couldn't build that one yet")).toBeTruthy();
    expect(screen.getByText("nosuchstep is not a step")).toBeTruthy();
  });
});

import { Rehearsal } from "../components/Rehearsal";
describe("Rehearsal", () => {
  it("shows the plain result and offers Turn it on only after a pass", async () => {
    vi.spyOn(api, "rehearse").mockResolvedValue({ rehearsal_id: "r" });
    vi.spyOn(api, "rehearsal").mockResolvedValue({ status: "passed", headline: "Last rehearsal passed", items: [{ step: "s", ok: true, text: "2 rows would be added to your sheet" }] });
    const on = vi.spyOn(api, "activate").mockResolvedValue({ id: "w", status: "active" });
    render(<Rehearsal id="w" name="Ava" />);
    fireEvent.click(screen.getByText(/Rehearse \(nothing is sent\)/));
    await waitFor(() => screen.getByText("Last rehearsal passed"), { timeout: 4000 });
    expect(screen.getByText(/2 rows would be added/)).toBeTruthy();
    fireEvent.click(screen.getByText("Turn it on"));
    await waitFor(() => expect(on).toHaveBeenCalledWith("w"));
    await waitFor(() => screen.getByText(/It's on/));
  });
  it("does not offer Turn it on after a failed rehearsal", async () => {
    vi.spyOn(api, "rehearse").mockResolvedValue({ rehearsal_id: "r" });
    vi.spyOn(api, "rehearsal").mockResolvedValue({ status: "failed", headline: "The rehearsal found problems", items: [{ step: "s", ok: false, text: "0 Slack messages would be posted" }] });
    render(<Rehearsal id="w" name="Ava" />);
    fireEvent.click(screen.getByText(/Rehearse \(nothing is sent\)/));
    await waitFor(() => screen.getByText("The rehearsal found problems"), { timeout: 4000 });
    expect(screen.queryByText("Turn it on")).toBeNull();
  });
});

describe("Build: refresh, connections, pointing", () => {
  it("brings back the proposal that was open before a refresh, with the answers so far", async () => {
    vi.spyOn(api, "templates").mockResolvedValue({ templates: [], details: {}, sinks: [], notifies: [] });
    vi.spyOn(api, "getDraft").mockResolvedValue({ draft: { message: "track my job emails", proposal: { ok: true, tries: 1, plain_summary: "x", spec, needs, problems: [], issues: [] }, answers: { "steps[2].params.channel": "jobs" } } });
    render(<Build name="Ava" open={() => {}} go={() => {}} />);
    await screen.findByText("Ava needs 3 answers");
    expect((screen.getByLabelText("Describe the workflow") as HTMLTextAreaElement).value).toBe("track my job emails");
    expect((screen.getByLabelText(/Which Slack channel/) as HTMLInputElement).value).toBe("jobs");
  });

  it("says which app to connect first and links to Connections; shows risk notes and points at the first open step", async () => {
    vi.spyOn(api, "templates").mockResolvedValue({ templates: [], details: {}, sinks: [], notifies: [] });
    vi.spyOn(api, "getDraft").mockResolvedValue({ draft: null });
    const issues = [
      { code: "credential.missing", path: "steps[1]", message: "needs a google connection", severity: "error" },
      { code: "credential.expiring", path: "steps[0].credential", message: "the connection expires soon", severity: "warning" },
    ];
    vi.spyOn(api, "propose").mockResolvedValue({ ok: true, tries: 1, plain_summary: "x", spec, needs, problems: [], issues });
    const go = vi.fn();
    render(<Build name="Ava" portrait="ava_01" open={() => {}} go={go} />);
    fireEvent.change(screen.getByLabelText("Describe the workflow"), { target: { value: "track my job emails" } });
    fireEvent.click(screen.getByText("Build"));
    await screen.findByText(/Connect Google first/);
    fireEvent.click(screen.getByText("Open Connections"));
    expect(go).toHaveBeenCalledWith("connections");
    expect(screen.getByText("The connection expires soon")).toBeTruthy();
    expect(screen.getByText(/needs a detail here: which words show up/)).toBeTruthy();
  });
});

describe("Build from the Overview", () => {
  it("starts building the sentence it was handed, without reopening an old draft", async () => {
    vi.spyOn(api, "templates").mockResolvedValue({ templates: [], details: {}, sinks: [], notifies: [] });
    const old = vi.spyOn(api, "getDraft").mockResolvedValue({ draft: null });
    const propose = vi.spyOn(api, "propose").mockResolvedValue({ ok: true, tries: 1, plain_summary: "x", spec, needs, problems: [], issues: [] });
    render(<Build name="Ava" seed="track my job emails" open={() => {}} go={() => {}} />);
    await screen.findByText("Ava needs 3 answers");
    expect(propose).toHaveBeenCalledWith("track my job emails");
    expect(old).not.toHaveBeenCalled();
  });
});
