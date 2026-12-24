import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { MachinesPanel } from "../../lib/types";
import type { Shown } from "../../state/picked";
import { TipProvider } from "../../ui/Tip";
import { machine } from "../machines/testing";
import { MachinesBox } from "./MachinesBox";

afterEach(cleanup);

const host = machine({ name: "build-1", host: true });
const other = machine({ name: "build-2" });
const panel = (rows = [host, other]): MachinesPanel =>
  ({ machines: rows, total: rows.length, online: rows.length, free_slots: 4, notices: [] } as unknown as MachinesPanel);
const shown = (m = host): Shown => ({ machine: m, isHost: m === host, samples: [], detailed: false, lastSeen: null });
const pressed = (name: string) => screen.getByRole("button", { name }).getAttribute("aria-pressed");

function draw(p: MachinesPanel, s: Shown) {
  render(<TipProvider><MachinesBox panel={p} shown={s} now={0} /></TipProvider>);
}

describe("which machine the panels show", () => {
  it("marks the host when it is the default", () => {
    draw(panel(), shown());
    expect(pressed("build-1")).toBe("true");
    expect(pressed("build-2")).toBe("false");
  });

  it("marks a picked machine and not the host", () => {
    draw(panel(), shown(other));
    expect(pressed("build-2")).toBe("true");
    expect(pressed("build-1")).toBe("false");
  });

  it("marks nothing with one machine alone", () => {
    draw(panel([host]), shown());
    expect(pressed("build-1")).toBe("false");
  });
});

describe("what a machine offers", () => {
  const many = (count: number) => Array.from({ length: count }, (_, i) =>
    machine({ name: `build-${i + 1}`, capabilities: ["linux", "docker", "cache-npm"], cpu_pct: 40, mem_pct: 20 }));

  it("is one line to press for one machine alone, with no list beside it", () => {
    draw(panel(many(1)), shown());
    expect(screen.getByRole("button", { name: "What it offers, 3 labels" })).toBeTruthy();
    expect(screen.queryByText("Package caches")).toBeNull();
    expect(screen.queryByText("cache-npm")).toBeNull();
  });

  it("opens beside the box from a machine's row, one at a time, and closes with the focus back", () => {
    draw(panel(many(2)), shown());
    const first = screen.getAllByRole("button", { name: /^What it offers, 3 labels/ })[0];
    fireEvent.click(first);
    const open = screen.getByRole("dialog", { name: "What build-1 offers" });
    expect(within(open).getByText("cache-npm")).toBeTruthy();
    fireEvent.keyDown(open, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(first);
  });

  it("is a button in the short rows, which keep every reading; the way to the page only past five", () => {
    draw(panel(many(5)), shown());
    expect(screen.getAllByRole("button", { name: /^What build-\d offers$/ })).toHaveLength(5);
    expect(screen.getAllByRole("meter")).toHaveLength(10);
    expect(screen.queryByText("All 5 machines")).toBeNull();
    cleanup();
    draw(panel(many(6)), shown());
    expect(screen.getByText("All 6 machines")).toBeTruthy();
  });
});
