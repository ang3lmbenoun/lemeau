import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Notifications } from "../components/Notifications";
import { api } from "../api";

const note = (o: object) => ({ id: "n1", workflow_id: "w1", run_id: "r1", title: "Job tracker: Google needs you to sign in again", body: "Google stopped trusting Lemeau. Reconnect Google.", action: "reconnect", app: "google", created_at: new Date().toISOString(), read_at: null, ...o });

describe("Notifications", () => {
  it("shows what needs you and sends reconnect messages to Connections", async () => {
    vi.spyOn(api, "notifications").mockResolvedValue({ items: [note({}) as never], unread: 1, email_enabled: false });
    const read = vi.spyOn(api, "readNotice").mockResolvedValue({ ok: true });
    const go = vi.fn();
    render(<Notifications go={go} openWorkflow={() => {}} />);
    const bell = await screen.findByLabelText("Notifications, 1 new");
    fireEvent.click(bell);
    expect(screen.getByText(/sign in again/)).toBeTruthy();
    expect(screen.getByText(/Email alerts are off/)).toBeTruthy();
    fireEvent.click(screen.getByText("Open Connections"));
    await waitFor(() => expect(read).toHaveBeenCalledWith("n1"));
    expect(go).toHaveBeenCalledWith("connections");
  });

  it("opens the workflow for fixes that live in the workflow", async () => {
    vi.spyOn(api, "notifications").mockResolvedValue({ items: [note({ action: "edit", title: "Slack cannot find that channel" }) as never], unread: 1, email_enabled: true });
    vi.spyOn(api, "readNotice").mockResolvedValue({ ok: true });
    const open = vi.fn();
    render(<Notifications go={() => {}} openWorkflow={open} />);
    fireEvent.click(await screen.findByLabelText("Notifications, 1 new"));
    fireEvent.click(screen.getByText("Open the workflow"));
    expect(open).toHaveBeenCalledWith("w1");
  });

  it("says nothing needs you when it is quiet", async () => {
    vi.spyOn(api, "notifications").mockResolvedValue({ items: [], unread: 0, email_enabled: true });
    render(<Notifications go={() => {}} openWorkflow={() => {}} />);
    fireEvent.click(await screen.findByLabelText("Notifications"));
    expect(screen.getByText(/Nothing needs you/)).toBeTruthy();
  });
});
