import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { TipProvider } from "../../ui/Tip";
import { NodeChecks } from "./NodeChecks";
import { machine } from "./testing";

afterEach(cleanup);

const DISK = { check: "disk", message: "1.2 GB free", fix: "free space: `mulebox storage clean`", since: 1000 };

describe("every check of each node, on Machines (M33.11)", () => {
  it("lists passing checks too, and a failing one with its fix", () => {
    const well = machine({ name: "build-1", health: { resting: false, problems: [], withheld: [], answers: 0, checked_at: 1,
                                                       ran: ["disk", "docker"] } });
    const low = machine({ name: "build-2", state: "resting",
                          health: { resting: true, problems: [DISK], withheld: [], answers: 0, checked_at: 1 } });
    render(<TipProvider><NodeChecks machines={[well, low]} /></TipProvider>);
    expect(screen.getByText("Every check passes")).toBeTruthy();
    expect(within(screen.getByRole("list", { name: "The checks of build-1" })).getAllByRole("listitem").length).toBeGreaterThan(1);
    expect(within(screen.getByRole("list", { name: "The checks of build-2" })).getByText(/fails since/)).toBeTruthy();
  });
});
