import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Workspace } from "../pages/Workspace";

const data = { workflows: [], runs: [], loaded: true, refresh: () => {}, credentials: [
  { ref: "cred_google", provider: "google", account_label: "me@gmail.com", status: "healthy", expires_at: null },
  { ref: "cred_slack", provider: "slack", account_label: "My Slack", status: "healthy", expires_at: null }] };
const mount = () => render(<Workspace name="Nora" portrait="p.png" editId={null} data={data} back={() => {}} open={() => {}} />);

describe("Workspace", () => {
  beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });

  it("searches the picker, adds a Lem, and lists what blocks saving", async () => {
    mount();
    await screen.findByText("Add a Lem");
    fireEvent.click(screen.getByText("Add a Lem"));
    fireEvent.change(screen.getByLabelText("Search Lems"), { target: { value: "gmail" } });
    fireEvent.click(screen.getByText("New Gmail message"));
    expect(screen.getByLabelText("Lem settings")).toBeTruthy();
    expect((screen.getByText("Save").closest("button") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/Add at least one more Lem|needs a connection/)).toBeTruthy();
  });

  it("shows unbuilt Lems as coming later and cannot add them", async () => {
    mount();
    fireEvent.click(await screen.findByText("Add a Lem"));
    expect(screen.getAllByText("Coming later").length).toBeGreaterThan(0);
    expect((screen.getByText("A webhook is called").closest("button") as HTMLButtonElement).disabled).toBe(true);
  });

  it("flags a Lem that still needs a connection", async () => {
    mount();
    const addLem = async (search: string, name: string) => { fireEvent.click(screen.getByText("Add a Lem")); fireEvent.change(screen.getByLabelText("Search Lems"), { target: { value: search } }); fireEvent.click(screen.getByText(name)); };
    await screen.findByText("Add a Lem");
    await addLem("gmail", "New Gmail message");
    fireEvent.change(screen.getByLabelText("Connection"), { target: { value: "cred_google" } });
    await addLem("agent", "AI Agent");
    expect(screen.getByText("Needs you")).toBeTruthy();
  });
});
