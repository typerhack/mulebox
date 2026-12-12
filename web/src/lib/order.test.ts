import { describe, expect, it } from "vitest";

import { changeOf, isDirty, levelChoices, levelName, levelsSet, nameProblem } from "./order";
import { placeBits } from "./orderPlace";
import type { Job, Rules } from "./types";

const rules = (more: Partial<Rules> = {}): Rules =>
  ({ projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false, ...more });
const job = (more: Partial<Job>): Job => ({ job_id: "job-1", state: "queued", kind: "job", position: 2, ...more });

describe("the order rules", () => {
  it("names a level by its word, and any other by its number", () => {
    expect([1, 0, -1, 2, -3].map((level) => levelName(level))).toEqual(["high", "normal", "low", "+2", "-3"]);
    expect(levelChoices(0).map(({ label }) => label)).toEqual(["High", "Normal", "Low"]);
    expect(levelChoices(-2)).toEqual([{ value: 1, label: "High" }, { value: 0, label: "Normal" }, { value: -1, label: "Low" }, { value: -2, label: "-2" }]);
  });

  it("sends only what differs, and 0 for an entry that goes", () => {
    const saved = rules({ projects: { "example-app": 1, "docs-site": -1 }, branches: { main: 1 } });
    const draft = rules({ projects: { "example-app": 1, "docs-site": 0, "example-api": 2 }, branches: {}, fair_turns: true, aging_min: 0 });
    expect(changeOf(saved, draft)).toEqual(
      { projects: { "docs-site": 0, "example-api": 2 }, branches: { main: 0 }, fair_turns: true, aging_min: 0 });
    expect(isDirty(saved, saved)).toBe(false);
    // An entry added and set back to normal before Save is no change.
    expect(isDirty(rules(), rules({ workflows: { CI: 0 } }))).toBe(false);
  });

  it("counts the levels that are set", () => {
    expect(levelsSet(rules({ projects: { a: 1, b: 0 }, github: -1 }))).toBe(2);
  });

  it("sends the mode and the quick lane's fields when they differ, and never for an older coordinator", () => {
    const saved = rules({ mode: "arrival", quick_lane: false, quick_limit_s: 60, quick_place: true });
    expect(changeOf(saved, { ...saved, mode: "quick", quick_limit_s: 90 })).toEqual({ mode: "quick", quick_limit_s: 90 });
    expect(changeOf(rules(), rules({ fair_turns: true }))).toEqual({ fair_turns: true });
  });

  it("refuses an empty, long or repeated name", () => {
    expect(nameProblem("", {})).toContain("Type");
    expect(nameProblem("x".repeat(101), {})).toContain("100");
    expect(nameProblem("main", { main: 1 })).toContain("already");
    expect(nameProblem("release/*", { main: 1 })).toBeNull();
    expect(nameProblem("constructor", { main: 1 })).toBeNull();
  });

  it("reads a name like a built-in property as any other name", () => {
    expect(changeOf(rules(), rules({ branches: { toString: 1 } }))).toEqual({ branches: { toString: 1 } });
    expect(isDirty(rules({ workflows: { constructor: 0 } as Record<string, number> }), rules())).toBe(false);
    expect(levelName(2, { low: -1, normal: 0, high: 1 })).toBe("+2");
  });
});

const text = (more: Partial<Job>, beside = false) => placeBits(job(more), undefined, beside).map((bit) => bit.text).join("; ");

describe("the reasons on a waiting row", () => {
  it("are absent with the defaults and nothing moved", () => {
    expect(placeBits(job({}))).toEqual([]);
  });

  it("put a move by hand first, naming the job it stands beside", () => {
    expect(text({ moved: "front", order: { by_hand: true, moved: { side: "front" } } })).toBe("moved to the front by hand");
    expect(text({ order: { by_hand: true, moved: { side: "before", job_id: "job-01abcxfzpmd", in_line: true } } }))
      .toBe("moved by hand, just ahead of xfzpmd");
    expect(text({ order: { by_hand: true, moved: { side: "after", job_id: "job-01abcxfzpmd", in_line: false } } }))
      .toContain("which has left the line");
    expect(text({ kind: "upgrade", order: { by_hand: true, moved: { side: "front" } } })).toBe("an upgrade, sent to go first");
  });

  it("name who moved or boosted a row, with the agent's icon for an agent and none for an upgrade", () => {
    const icon = (more: Partial<Job>) => placeBits(job(more))[0].Icon.displayName;
    const agent = { side: "front", by: "agent" as const, agent: "Claude Code", boost: true };
    expect(text({ boost: true, order: { by_hand: true, moved: agent } })).toBe("boosted by Claude Code, goes first");
    expect(icon({ boost: true, order: { by_hand: true, moved: agent } })).toBe("Bot");
    expect(text({ boost: true, order: { by_hand: true, moved: { side: "front", by: "hand", boost: true } } }))
      .toBe("boosted by hand, goes first");
    expect(icon({ boost: true, order: { by_hand: true, moved: { side: "front", by: "hand", boost: true } } })).toBe("Zap");
    expect(text({ order: { by_hand: true, moved: { side: "front", by: "dashboard" } } })).toBe("moved to the front on the dashboard");
    expect(icon({ kind: "upgrade", order: { by_hand: true, moved: { side: "front", by: "system" } } })).toBe("Cog");
  });

  it("say the levels in words, then the turn and the usual length", () => {
    const order = { level: 1, levels: [{ rule: "project", name: "example-app", level: 1 }], turn: 2, usual_s: 240 };
    expect(text({ order })).toBe("ahead: project high; fair turn 2; usually 4m");
    expect(text({ order: { level: -2, levels: [{ rule: "workflow", name: "Nightly build", level: -2 }] } }))
      .toBe("behind: workflow Nightly build -2");
    expect(text({ order: { level: 0, levels: [{ rule: "project", name: "a", level: -1 }, { rule: "waited", over: 90, level: 1 }] } }))
      .toBe("level 0: project low, waited 1h 30m or more");
    expect(text({ order: { level: 0, levels: [], usual_s: null, counted_as_s: 180 } }))
      .toBe("no usual length yet, counted as 3m");
    expect(text({ order: { level: 0, levels: [] } })).toBe("in order of arrival");
  });

  it("say the quick lane in the coordinator's words, and not quick only where it would be expected", () => {
    const lane = { level: 0, levels: [], limit_s: 60 };
    expect(text({ order: { ...lane, quick: true, passed: false, runs: 5, usual_s: 12, longest_s: 14 } })).toBe("quick lane: usually 12s");
    expect(text({ order: { ...lane, quick: true, passed: false, runs: 5, usual_s: 12, longest_s: 14 } }, true))
      .toBe("quick lane: usually 12s, runs beside others");
    expect(text({ order: { ...lane, quick: false, passed: true, runs: 9, usual_s: 720, longest_s: 800 } }))
      .toBe("a quick job took a slot ahead of it once; the next free slot is its");
    expect(text({ order: { ...lane, quick: false, passed: false, runs: 20, usual_s: 40, longest_s: 540 } }))
      .toBe("in order of arrival; not quick: took 9m once in its last 20 runs");
    expect(text({ order: { ...lane, quick: false, passed: false, runs: 0, usual_s: null } })).toBe("in order of arrival; no usual length yet");
    expect(text({ order: { ...lane, quick: false, passed: false, runs: 2, usual_s: 5, longest_s: 6 } }))
      .toBe("in order of arrival; not quick yet: 2 past runs, the lane needs 3");
    // A job that is simply long gets no line about the lane.
    expect(text({ order: { ...lane, quick: false, passed: false, runs: 20, usual_s: 720, longest_s: 800 } })).toBe("in order of arrival");
    expect(text({ kind: "runner", order: { ...lane, quick: false, passed: false, runs: 0, workflow_unknown: true } }))
      .toBe("in order of arrival; not quick: its runner names no workflow");
  });
});
