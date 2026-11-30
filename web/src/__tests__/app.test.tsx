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
});
