import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { arranged, floorOf, indexAt, movesTo, placeAt } from "../../lib/drag";
import type { Job } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { WaitList } from "./WaitList";

const row = (n: number, more: Partial<Job> = {}): Job =>
  ({ job_id: `job-${n}`, project: "example-app", job: `j${n}`, state: "queued", kind: "job", position: n, ...more });
const ids = (rows: Job[]) => rows.map((j) => j.job_id);

describe("the drag's arithmetic", () => {
  const rows = [row(1), row(3), row(4), row(7)];  // one machine's line; positions are the whole line's

  it("arranges the list with the held row where it would land", () => {
    expect(ids(arranged(rows, "job-7", 0))).toEqual(["job-7", "job-1", "job-3", "job-4"]);
    expect(ids(arranged(rows, "job-1", 9))).toEqual(["job-3", "job-4", "job-7", "job-1"]);
  });

  it("lands before the row it passes going up, after it going down", () => {
    expect(placeAt(rows, "job-7", 1)).toBe(3);
    expect(placeAt(rows, "job-1", 2)).toBe(4);
    expect(placeAt(rows, "job-3", 1)).toBeNull();
    expect(movesTo(7, 3)).toEqual({ action: "up", count: 4 });
    expect(movesTo(1, 4)).toEqual({ action: "down", count: 3 });
    expect(movesTo(4, 4)).toBeNull();
  });

  it("keeps a row that is not boosted under the boosted rows", () => {
    const line = [row(1, { boost: true }), row(2, { boost: true }), row(3), row(4)];
    expect(floorOf(line, "job-4")).toBe(2);
    expect(floorOf(line, "job-2")).toBe(0);
  });

  it("points at the row whose middle is below the pointer", () => {
    expect(indexAt(5, [10, 30, 50])).toBe(0);
    expect(indexAt(40, [10, 30, 50])).toBe(2);
    expect(indexAt(90, [10, 30, 50])).toBe(3);
  });
});

describe("dragging by keyboard", () => {
  const sent: string[] = [];
  beforeEach(() => {
    tokenStore.set("t");
    sent.length = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (String(url).includes("/control")) sent.push(JSON.parse(String(init?.body)).action);
      return new Response(JSON.stringify(String(url).includes("preview") ? { estimates: {} } : { ok: true }),
                          { status: 200, headers: { "Content-Type": "application/json" } });
    }));
  });
  afterEach(() => { cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); });

  const list = () => render(<TipProvider><WaitList jobs={[row(1), row(2), row(3)]} total={3} machineCount={1} label="Waiting" /></TipProvider>);
  const names = () => screen.getAllByRole("listitem").map((li) => li.querySelector("[aria-label^='Position']")?.textContent);

  it("picks a row up, moves it, and drops it with the arrows' own moves", async () => {
    list();
    const handle = screen.getByRole("button", { name: /Drag example-app \/ j3/ });
    fireEvent.keyDown(handle, { key: " " });
    fireEvent.keyDown(handle, { key: "ArrowUp" });
    fireEvent.keyDown(handle, { key: "ArrowUp" });
    expect(names()).toEqual(["3", "1", "2"]);
    fireEvent.keyDown(handle, { key: " " });
    await waitFor(() => expect(sent).toEqual(["up", "up"]));
  });

  it("puts it back on Escape, sending nothing", async () => {
    list();
    const handle = screen.getByRole("button", { name: /Drag example-app \/ j1/ });
    fireEvent.keyDown(handle, { key: " " });
    fireEvent.keyDown(handle, { key: "ArrowDown" });
    fireEvent.keyDown(handle, { key: "Escape" });
    expect(names()).toEqual(["1", "2", "3"]);
    expect(sent).toEqual([]);
  });
});
