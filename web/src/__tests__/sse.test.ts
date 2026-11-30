import { describe, expect, it } from "vitest";
import { SSEParser } from "../sse";

describe("SSEParser", () => {
  it("returns whole events and keeps partial ones for the next chunk", () => {
    const p = new SSEParser();
    expect(p.push('event: token\ndata: {"text":"Hel')).toEqual([]);
    const out = p.push('lo"}\n\nevent: done\ndata: {}\n\n');
    expect(out.map((e) => e.event)).toEqual(["token", "done"]);
    expect((out[0] as any).data.text).toBe("Hello");
  });
});
