import { describe, expect, it } from "vitest";

import { foundBy, hitParts, isSet, levelEntries, restNote, shownEntries, withLevel } from "./orderFind";
import { flip, inForce, quickCount, undoKind, undone } from "./orderMode";
import type { Job, Rules, RulesBody } from "./types";

const rules = (more: Partial<Rules> = {}): Rules => ({ projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30,
  shortest_first: false, fair_turns: false, mode: "arrival", quick_lane: false, quick_limit_s: 60, quick_place: true, ...more });

describe("the order choice", () => {
  it("says what is in force: Arrival no switch, Quick jobs first the lane alone, Custom as stored", () => {
    const stored = rules({ fair_turns: true, shortest_first: true });
    expect(inForce(stored)).toMatchObject({ fair_turns: false, shortest_first: false, quick_lane: false });
    expect(inForce({ ...stored, mode: "quick" })).toMatchObject({ fair_turns: false, shortest_first: false, quick_lane: true });
    expect(inForce({ ...stored, mode: "custom" })).toMatchObject({ fair_turns: true, shortest_first: true, quick_lane: false });
  });

  it("moves to Custom when a switch is moved under another choice, keeping what was in force, with its undo", () => {
    const quick = rules({ mode: "quick", shortest_first: true });  // a switch stored from an earlier Custom
    const { rules: next, moved, touched } = flip(quick, "fair_turns", true);
    expect(next).toMatchObject({ mode: "custom", quick_lane: true, fair_turns: true, shortest_first: false });
    expect(moved).toEqual({ from: "quick", name: "fair_turns", on: true,
                            after: { quick_lane: true, fair_turns: true, shortest_first: false },
                            back: { mode: "quick", quick_lane: false, fair_turns: false, shortest_first: true } });
    expect([...touched].sort()).toEqual(["fair_turns", "quick_lane", "shortest_first"]);  // all three are the owner's now
    expect(undoKind(next, moved!)).toBe("all");
    expect(undone(next, moved!)).toEqual(quick);
    expect(flip(rules({ mode: "custom" }), "quick_lane", true))
      .toEqual({ rules: rules({ mode: "custom", quick_lane: true }), moved: null, touched: ["quick_lane"] });
  });

  it("undoes only the switch that moved the choice once another was changed after it", () => {
    const { rules: custom, moved } = flip(rules({ mode: "arrival" }), "fair_turns", true);
    const later = flip(custom, "shortest_first", true).rules;
    expect(undoKind(later, moved!)).toBe("one");
    expect(undone(later, moved!)).toMatchObject({ mode: "custom", fair_turns: false, shortest_first: true });
    // The same switch turned back by hand is no later edit of another: Undo still restores all.
    expect(undoKind(flip(custom, "fair_turns", false).rules, moved!)).toBe("all");
  });

  it("flips only the switch for a coordinator that has no modes", () => {
    const old: Rules = { projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false };
    expect(flip(old, "fair_turns", true)).toEqual({ rules: { ...old, fair_turns: true }, moved: null, touched: ["fair_turns"] });
    expect(inForce(old)).toBe(old);
  });

  it("counts the waiting jobs that are quick under a limit", () => {
    const now = { min_runs: 3, waiting: [{ runs: 3, longest_s: 12, can: true }, { runs: 20, longest_s: 75, can: true },
      { runs: 2, longest_s: 5, can: true }, { runs: 0, longest_s: null, can: true }, { runs: 9, longest_s: 4, can: false }] };
    expect(quickCount(now, 60)).toEqual({ quick: 1, of: 5 });
    expect(quickCount(now, 90)).toEqual({ quick: 2, of: 5 });
    expect(quickCount(undefined, 60)).toBeNull();
  });
});

describe("the levels of the Order window", () => {
  const body: RulesBody = { rules: rules({ projects: { "example-api": 1 }, branches: { "release/*": -1 } }), defaults: rules(),
    levels: { min: -3, max: 3, words: { low: -1, normal: 0, high: 1 } }, projects: ["drill-a", "example-api", "example-app"], now: 1000,
    project_activity: [{ name: "drill-a", last_run: 0, runs_7d: 0 }, { name: "example-api", last_run: 990, runs_7d: 2 },
                       { name: "example-app", last_run: 900, runs_7d: 1 }] };
  const queued: Job[] = [{ job_id: "job-1", state: "queued", kind: "job", project: "example-app", job: "e2e" }];
  const entries = levelEntries(body, body.rules, queued, 1000);

  it("lists what is set, or everything, projects in use first", () => {
    expect(shownEntries(entries, "set", "").map((entry) => entry.key)).toEqual(["project example-api", "branch release/*"]);
    expect(shownEntries(entries, "all", "").map((entry) => [entry.section, entry.name])).toEqual([
      ["active", "example-api"], ["active", "example-app"], ["other", "drill-a"], ["branches", "release/*"], ["github", "github"]]);
    expect(restNote(entries)).toBe("Everything else is Normal: 2 projects, and every GitHub run.");
  });

  it("finds by a part of a name in any case, and a project by a job of it that waits", () => {
    expect(shownEntries(entries, "all", "DRI").map((entry) => entry.name)).toEqual(["drill-a"]);
    expect(shownEntries(entries, "set", "DRI")).toEqual([]);  // "Set" stays what is set, typed or not
    expect(shownEntries(entries, "set", "API").map((entry) => entry.name)).toEqual(["example-api"]);
    const byJob = shownEntries(entries, "all", "e2e");
    expect(byJob.map((entry) => entry.name)).toEqual(["example-app"]);
    expect(foundBy(byJob[0], "e2e")).toBe("e2e");
    expect(foundBy(entries[0], "api")).toBeNull();
    expect(hitParts("drill-a", "RI")).toEqual(["d", "ri", "ll-a"]);
    expect(hitParts("drill-a", "x")).toBeNull();
  });

  it("counts a level put back to Normal as not set, and keeps its row only where it was edited", () => {
    const draft = withLevel(withLevel(body.rules, entries[0], 0), { map: null, name: "github" }, -1);
    expect(draft.projects["example-api"]).toBe(0);
    expect(draft.github).toBe(-1);
    const again = levelEntries(body, draft, queued, 1000);
    expect(again.filter(isSet).map((entry) => entry.key)).toEqual(["branch release/*", "github"]);
    expect(shownEntries(again, "set", "").map((entry) => entry.key)).toEqual(["branch release/*", "github"]);
    expect(shownEntries(again, "set", "", new Set(["project example-api"])).map((entry) => entry.key))
      .toEqual(["project example-api", "branch release/*", "github"]);
    expect(restNote(again)).toBe("Everything else is Normal: 3 projects.");
  });
});
