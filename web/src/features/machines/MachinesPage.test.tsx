import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import * as Tooltip from "@radix-ui/react-tooltip";
import { afterEach, expect, it, vi } from "vitest";

import { MachinesPage } from "./MachinesPage";
import { machine } from "./testing";

const machines = [
  machine({ name: "build-1", capabilities: ["linux", "docker", "cache-npm"] }),
  machine({ name: "build-2", capabilities: ["linux"] }),
];
vi.mock("../../state/live", async (actual) => ({
  ...await actual<object>(), useMachines: () => ({ machines, online: 2, total: 2, free_slots: 2 }),
}));
afterEach(cleanup);

it("says what a machine offers in one line, and opens its labels under it", () => {
  render(<Tooltip.Provider><MachinesPage /></Tooltip.Provider>);
  expect(screen.queryByText("cache-npm")).toBeNull();
  const button = screen.getAllByTitle("What build-1 offers")[0];
  expect(button.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(button);
  expect(button.getAttribute("aria-expanded")).toBe("true");
  const row = document.getElementById(button.getAttribute("aria-controls") ?? "") as HTMLElement;
  expect(within(row).getByText("cache-npm")).toBeTruthy();
  expect(within(row).getByRole("button", { name: /Copy the labels/ })).toBeTruthy();
  fireEvent.click(screen.getAllByTitle("What build-2 offers")[0]);
  expect(screen.queryByText("cache-npm")).toBeNull();   // one machine's at a time
  fireEvent.click(screen.getAllByTitle("What build-2 offers")[0]);
  expect(document.querySelector(".health-row")).toBeNull();
});
