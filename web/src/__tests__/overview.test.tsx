import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Overview } from "../pages/Overview";

const data = { workflows: [], runs: [], credentials: [], loaded: true };

describe("Overview", () => {
  it("shows the headline, quick actions and templates, and sends a described workflow to Build", () => {
    const build = vi.fn();
    render(<Overview data={data} who="Angel" build={build} focusKey={0} go={() => {}} open={() => {}} />);
    expect(screen.getByText("What would you like to automate today?")).toBeTruthy();
    expect(screen.getByText("Create Workflow")).toBeTruthy();
    expect(screen.getByText("Popular templates")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Describe a workflow"), { target: { value: "Email me invoices" } });
    fireEvent.click(screen.getByLabelText("Build this workflow"));
    expect(build).toHaveBeenCalledWith("Email me invoices");
  });
});
