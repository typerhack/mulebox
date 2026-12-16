import { act, fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { endedBetween, holdOf, tabOf } from "../../lib/ended";
import { heldStore } from "../../state/ended";
import { CLOSE, FRAME, LEAVE, ended, now, running, show, slot, snap, start, told, setUpEnds, wait } from "./ends.testing";

setUpEnds();

describe("which cards just ended", () => {
  it("finds a running job that is now in recent, with its place and hold", () => {
    const before = snap([running("a"), running("b")]);
    const found = endedBetween(before, snap([running("a")], [ended("b", "failed")]));
    expect(found).toHaveLength(1);
    expect(found[0]).toMatchObject({ id: "job-b", index: 1, state: "failed", drawn: "failed", hold_ms: 8000 });
    expect(found[0].job.doing?.cpu_pct).toBe(0);
  });

  it("leaves out holds, upgrades, a quick-place row, an old end and the first snapshot", () => {
    const before = snap([running("h", { kind: "hold" }), running("u", { kind: "upgrade" }), running("q", { place: "quick" }), running("o")]);
    const old = { ...ended("o", "passed"), finished_at: now() - 600 };
    expect(endedBetween(before, snap([], [ended("h", "passed"), ended("u", "passed"), ended("q", "passed"), old]))).toEqual([]);
    expect(endedBetween(null, snap([], [ended("o", "passed")]))).toEqual([]);
  });

  it("holds each end as long as decided, and marks the tab that lists it", () => {
    expect([holdOf("passed"), holdOf("failed"), holdOf("cancelled"), holdOf("timed_out")]).toEqual([5000, 8000, 4000, 8000]);
    expect([tabOf("passed"), tabOf("failed"), tabOf("timed_out"), tabOf("cancelled")]).toEqual(["passed", "failed", "failed", "recent"]);
  });
});

describe("a card whose job ended", () => {
  for (const [state, hold, word] of [["passed", 5000, "Passed"], ["failed", 8000, "Failed"], ["cancelled", 4000, "Cancelled"]] as const) {
    it(`holds ${hold / 1000} s when ${state}, then leaves`, () => {
      start(["a", "b"]);
      show(snap([running("b")], [ended("a", state)]));
      expect(slot("a")).not.toBeNull();
      expect(slot("a")!.querySelector("svg")!.dataset.end).toBeUndefined();  // still the turning ring
      wait(FRAME);
      expect(slot("a")!.querySelector("svg")!.dataset.end).toBe(state);
      wait(CLOSE);
      expect(screen.getByRole("img", { name: word })).toBeTruthy();
      expect(slot("a")!.textContent).toContain(word);
      expect(slot("a")!.textContent).toContain(state === "cancelled" ? "after 1m 02s" : "in 1m 02s");
      wait(hold - 1);
      expect(slot("a")!.className).not.toContain("ended-leaving");
      wait(1);
      expect(slot("a")!.className).toContain("ended-leaving");
      wait(LEAVE);
      expect(slot("a")).toBeNull();
    });
  }

  it("stops its clock while the pointer is on it, and keeps a moment after", () => {
    start(["a"]);
    show(snap([], [ended("a", "passed")]));
    wait(told + 1000);
    fireEvent.pointerEnter(slot("a")!);
    wait(30_000);
    expect(slot("a")!.className).not.toContain("ended-leaving");
    fireEvent.pointerLeave(slot("a")!);
    wait(3999);  // 4 s were left, more than the 1.5 s kept after the pointer goes
    expect(slot("a")!.className).not.toContain("ended-leaving");
    wait(1);
    expect(slot("a")!.className).toContain("ended-leaving");
  });

  it("stops its clock while the focus is in it", () => {
    start(["a"]);
    show(snap([], [ended("a", "cancelled")]));
    wait(told + 3900);
    act(() => { slot("a")!.querySelector<HTMLElement>("a[href]")!.focus(); });
    wait(20_000);
    expect(slot("a")).not.toBeNull();
    act(() => { slot("a")!.querySelector<HTMLElement>("a[href]")!.blur(); });
    wait(1499);
    expect(slot("a")!.className).not.toContain("ended-leaving");
    wait(1);
    expect(slot("a")!.className).toContain("ended-leaving");
  });

  it("counts only while the page is visible", () => {
    start(["a"]);
    let hidden = false;
    vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
    show(snap([], [ended("a", "passed")]));
    wait(told + 2000);
    hidden = true;
    act(() => { document.dispatchEvent(new Event("visibilitychange")); });
    wait(60_000);
    expect(slot("a")!.className).not.toContain("ended-leaving");
    hidden = false;
    act(() => { document.dispatchEvent(new Event("visibilitychange")); });
    wait(2999);
    expect(slot("a")!.className).not.toContain("ended-leaving");
    wait(1);
    expect(slot("a")!.className).toContain("ended-leaving");
  });

  it("holds no end that came while the page was hidden; its tab is marked", () => {
    start(["a", "b"]);
    vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    show(snap([], [ended("a", "passed"), ended("b", "failed")]));
    expect(heldStore.get()).toHaveLength(0);
    expect(slot("a")).toBeNull();
    expect(screen.getByRole("tab", { name: /^Failed/ }).querySelector("[data-mark]")).not.toBeNull();
  });

  it("leaves one after another when several are due together", () => {
    start(["a", "b"]);
    show(snap([], [ended("a", "passed"), ended("b", "passed")]));
    wait(told + 5000);
    const leaving = () => ["a", "b"].filter((id) => slot(id)?.className.includes("ended-leaving"));
    expect(leaving()).toHaveLength(1);
    wait(LEAVE);
    expect(leaving()).toHaveLength(1);
    expect(document.querySelectorAll("[data-ended]")).toHaveLength(1);
    wait(LEAVE);
    expect(document.querySelectorAll("[data-ended]")).toHaveLength(0);
  });

  it("keeps its place in the lane, among the cards still running", () => {
    start(["a", "b", "c"]);
    show(snap([running("a"), running("c")], [ended("b", "failed")]));
    const names = [...document.querySelectorAll(".job-card a[href*='job-']")].map((link) => link.getAttribute("href"));
    expect(names.map((href) => href?.match(/job-(\w)/)?.[1])).toEqual(["a", "b", "c"]);
  });

  it("with reduced motion swaps its icon at once and holds as long", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce"), addEventListener() {}, removeEventListener() {} }));
    start(["a"]);
    show(snap([], [ended("a", "passed")]));
    wait(FRAME);
    expect(screen.getByRole("img", { name: "Passed" })).toBeTruthy();
    wait(4999);
    expect(slot("a")).not.toBeNull();
    wait(1);
    expect(slot("a")).toBeNull();
  });
});

describe("the tab of a result", () => {
  const tab = (name: RegExp) => screen.getByRole("tab", { name });

  it("shows its icon until that tab is opened, a cancel on Recent", () => {
    start(["a", "b", "c"]);
    show(snap([], [ended("a", "passed"), ended("b", "failed"), ended("c", "cancelled")]));
    expect(tab(/^Passed/).querySelector("[data-mark]")).not.toBeNull();
    expect(tab(/^Failed/).querySelector("[data-mark]")).not.toBeNull();
    expect(tab(/^Recent/).querySelector("[data-mark]")).not.toBeNull();
    expect(tab(/^Passed/).querySelector('[aria-label^="Passed: 1 new"]')).not.toBeNull();
    fireEvent.click(tab(/^Passed/));
    expect(tab(/^Passed/).querySelector("[data-mark]")).toBeNull();
    expect(tab(/^Failed/).querySelector("[data-mark]")).not.toBeNull();
  });

  it("is not marked when it is the tab open, and no card holds off the Queue tab", () => {
    start(["a"]);
    fireEvent.click(tab(/^Passed/));
    show(snap([], [ended("a", "passed")]));
    expect(tab(/^Passed/).querySelector("[data-mark]")).toBeNull();
    expect(heldStore.get()).toHaveLength(0);
  });
});
