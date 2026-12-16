// A job's end on its card, the cases found in review (M33.15): a rerun, focus at the moment of
// leaving, a focused button the end removes, the tab marks' list, the order of held cards and a
// lane that changes its layout under a held card.

import { act } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Job } from "../../lib/types";
import { marksStore } from "../../state/ended";
import { CLOSE, FRAME, LEAVE, ended, running, show, slot, snap, start, setUpEnds, told, wait } from "./ends.testing";

setUpEnds();

const leaving = (id: string) => Boolean(slot(id)?.className.includes("ended-leaving"));
const order = () => [...document.querySelectorAll(".job-card a[href*='job-']")].map((link) => link.getAttribute("href")?.match(/job-(\w)/)?.[1]);

describe("a held card", () => {
  it("goes at once when its job runs again under the same id", () => {
    start(["a"]);
    show(snap([], [ended("a", "passed")]));
    expect(slot("a")).not.toBeNull();
    show(snap([running("a")], [ended("a", "passed")]));
    expect(slot("a")).toBeNull();
    expect(order()).toEqual(["a"]);
  });

  it("waits while the focus is in it when its turn to leave comes, and gives the focus on when it must go", () => {
    start(["a", "b", "c"]);
    show(snap([running("c")], [ended("a", "passed"), ended("b", "passed")]));
    wait(told + 5000);
    const first = leaving("a") ? "a" : "b", second = first === "a" ? "b" : "a";
    act(() => { slot(second)!.querySelector<HTMLElement>("a[href]")!.focus(); });
    wait(LEAVE * 3);
    expect(slot(second)).not.toBeNull();
    expect(leaving(second)).toBe(false);
    act(() => { slot(second)!.querySelector<HTMLElement>("a[href]")!.blur(); });
    wait(1500);
    expect(leaving(second)).toBe(true);
    // the focus comes in while it fades: when it is gone, the focus is on the next card, not the page
    act(() => { slot(second)!.querySelector<HTMLElement>("a[href]")!.focus(); });
    wait(LEAVE);
    expect(slot(second)).toBeNull();
    expect(document.activeElement).not.toBe(document.body);
    expect(document.activeElement?.closest("section")).not.toBeNull();
  });

  it("counts on when the focused button its end removes is gone", () => {
    start(["a"]);
    show(snap([], [ended("a", "passed")]));
    wait(FRAME);
    const copy = slot("a")!.querySelector<HTMLButtonElement>("button[aria-label^='Copy']")!;
    act(() => { copy.focus(); });
    wait(CLOSE);
    expect(slot("a")!.querySelector("button[aria-label^='Copy']")).toBeNull();
    wait(5000 + 1500);
    expect(slot("a") === null || leaving("a")).toBe(true);
  });

  it("keeps its place among the held ones when ends follow each other", () => {
    start(["a", "b", "c"]);
    show(snap([running("b"), running("c")], [ended("a", "passed")]));
    show(snap([running("c")], [ended("b", "passed"), ended("a", "passed")]));
    expect(order()).toEqual(["a", "b", "c"]);
    wait(told + 5000 + LEAVE);  // a leaves
    expect(order()).toEqual(["b", "c"]);
  });

  it("goes on where it was when its lane changes layout", () => {
    start(["a", "b"]);
    show(snap([running("b")], [ended("a", "passed")]));
    wait(told + 2000);
    const waiting: Job = { job_id: "job-w", project: "proj-w", job: "check", state: "queued", kind: "job", section: "queued",
                           position: 1, can_run_on: ["build-1"] };
    show({ ...snap([running("b")], [ended("a", "passed")]), queued: [waiting] });
    expect(slot("a")!.querySelector("svg")!.hasAttribute("data-told")).toBe(true);
    wait(3000);
    expect(leaving("a")).toBe(true);
  });
});

describe("the tab marks", () => {
  it("keep one per job and drop a job the tab no longer lists", () => {
    start(["a"]);
    show(snap([], [ended("a", "failed")]));
    show(snap([running("a")], [ended("a", "failed")]));
    show(snap([], [ended("a", "failed")]));
    expect(marksStore.get().failed).toHaveLength(1);
    show(snap([], [ended("x", "passed")]));
    expect(marksStore.get().failed).toHaveLength(0);
  });
});
