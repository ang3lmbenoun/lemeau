import { describe, expect, it } from "vitest";
import { needsAttention, type Data } from "../lib/data";

const base: Data = { workflows: [], runs: [], credentials: [], loaded: true };

describe("needsAttention", () => {
  it("is empty when everything is healthy", () => {
    expect(needsAttention({ ...base, credentials: [{ ref: "g", provider: "google", account_label: "me", status: "healthy", expires_at: "2026-12-07T00:00:00" }] })).toEqual([]);
  });
  it("flags unhealthy connections, errored workflows and failed runs", () => {
    const out = needsAttention({
      workflows: [{ id: "w1", name: "Job tracker", status: "error", created_at: "" }],
      runs: [{ id: "r1", workflow_id: "w1", status: "failed", error_code: "x", created_at: "" }],
      credentials: [{ ref: "s", provider: "slack", account_label: "t", status: "needs_reauth", expires_at: null }], loaded: true,
    });
    expect(out.map((a) => a.target).sort()).toEqual(["automations", "connections", "operations"]);
  });
});
