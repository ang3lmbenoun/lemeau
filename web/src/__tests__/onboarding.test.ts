import { describe, expect, it } from "vitest";
import { QUESTIONS, answerLabel } from "../onboarding";

describe("onboarding", () => {
  it("every question produces a valid profile update", () => {
    for (const q of QUESTIONS) {
      const a = q.kind === "multi" ? [q.options?.[0]?.value ?? "x"] : q.kind === "choice" ? q.options![0].value : "Dana";
      expect(Object.keys(q.toUpdate(a)).length).toBeGreaterThan(0);
    }
  });
  it("shows option labels, not raw values", () => {
    const q = QUESTIONS.find((x) => x.kind === "choice")!;
    expect(answerLabel(q, q.options![0].value)).toBe(q.options![0].label);
  });
});
