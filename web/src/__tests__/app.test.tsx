import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";

afterEach(() => vi.restoreAllMocks());

describe("App", () => {
  it("shows the sign-in form when there is no session", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: { code: "auth.required", message: "Sign in" } }), { status: 401 })));
    render(<App />);
    await waitFor(() => expect(screen.getByLabelText("Email")).toBeTruthy());
  });
  it("sends a signed-in user without a companion to the builder", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/me")) return new Response(JSON.stringify({ id: "1", email: "a@b.io" }));
      if (url.endsWith("/companion")) return new Response("{}", { status: 404 });
      return new Response(JSON.stringify({ profile: { onboarded: false }, known_terms: [], version: 0 }));
    }));
    render(<App />);
    await waitFor(() => expect(screen.getByText("Meet your companion")).toBeTruthy());
  });
  it("offers the demo only when the server has it switched on, and opens a guest session", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.endsWith("/auth/config")) return new Response(JSON.stringify({ demo: true, signup: true }));
      if (url.endsWith("/auth/guest")) return new Response(JSON.stringify({ user: { id: "g", email: "guest-1@demo.lemeau.invalid" } }));
      return new Response(JSON.stringify({ detail: { code: "auth.required", message: "Sign in" } }), { status: 401 });
    }));
    render(<App />);
    const btn = await screen.findByRole("button", { name: /try the demo/i }, { timeout: 8000 });
    btn.click();
    await waitFor(() => expect(calls).toContain("POST /api/auth/guest"));
  });
  it("hides the demo button when the demo is off", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.endsWith("/auth/config")) return new Response(JSON.stringify({ demo: false, signup: true }));
      return new Response(JSON.stringify({ detail: { code: "auth.required", message: "Sign in" } }), { status: 401 });
    }));
    render(<App />);
    await screen.findByLabelText("Email");
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("button", { name: /try the demo/i })).toBeNull();
  });
});
