import { describe, expect, it } from "vitest";
import { addLem, blank, blockers, moveLem, removeLem, setCredential, setParam } from "../lib/specEdit";
import { search } from "../lib/catalog";

const base = () => addLem(addLem(addLem(blank(), "gmail.new_message"), "ai.extract"), "slack.post_message");

describe("spec editing", () => {
  it("adds a start and steps and links them in a line", () => {
    const s = base();
    expect(s.trigger.type).toBe("gmail.new_message");
    expect(s.steps.map((x) => x.type)).toEqual(["ai.extract", "slack.post_message"]);
    expect(s.edges).toEqual([{ from: "new_message", to: "extract" }, { from: "extract", to: "post_message" }]);
  });
  it("gives repeated Lems different ids", () => {
    const s = addLem(base(), "slack.post_message");
    expect(new Set(s.steps.map((x) => x.id)).size).toBe(3);
  });
  it("moves and removes, keeping the line intact", () => {
    let s = moveLem(base(), "post_message", -1);
    expect(s.steps.map((x) => x.id)).toEqual(["post_message", "extract"]);
    expect(moveLem(s, "post_message", -1)).toBe(s);
    s = removeLem(s, "extract");
    expect(s.edges).toEqual([{ from: "new_message", to: "post_message" }]);
  });
  it("edits fields and connections without touching the original", () => {
    const a = base();
    const b = setCredential(setParam(a, "post_message", "channel", "#jobs"), "post_message", "cred_slack");
    expect(b.steps[1].params?.channel).toBe("#jobs");
    expect(a.steps[1].params?.channel).toContain("<ASK:");
  });
  it("lists what blocks saving in plain words", () => {
    const b = blockers(base(), (t) => t);
    expect(b).toContain("gmail.new_message needs a connection.");
    expect(b.some((x) => x.includes("still has a question"))).toBe(true);
    expect(blockers(blank(), (t) => t).length).toBe(2);
  });
  it("does not add Lems that are not built", () => {
    expect(addLem(blank(), "webhook.receive").trigger).toBeUndefined();
  });
  it("searches by words", () => {
    expect(search("claude").map((l) => l.type)).toContain("ai.agent");
    expect(search("sheet").map((l) => l.type)).toEqual(["sheets.upsert_row"]);
  });
});
