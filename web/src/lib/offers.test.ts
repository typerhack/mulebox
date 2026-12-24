import { describe, expect, it } from "vitest";

import { machine } from "../features/machines/testing";
import { offerGroups, offersLine } from "./offers";

const words = (capabilities: string[], more = {}) =>
  offerGroups(machine({ capabilities, ...more })).map((g) => [g.head, ...g.offers.map((o) => o.word)]);

describe("what a node offers, under plain headings", () => {
  it("sorts the labels it knows, in the headings' own order", () => {
    expect(words(["cache-npm", "walled-build", "job-slices", "playwright", "docker", "toolchain-go"])).toEqual([
      ["Runs", "Docker", "Playwright"], ["Package caches", "npm"], ["Toolchains", "Go"],
      ["Keeping jobs apart", "walled builds"], ["mulebox's own", "job slices"]]);
  });
  it("keeps every label: a version is a toolchain, what it does not know is said as typed", () => {
    expect(words(["node 22", "xcode-26", "gpu", "later-v2"])).toEqual([
      ["Runs", "xcode-26"], ["Toolchains", "node 22"], ["Also", "gpu", "later-v2"]]);
  });
  it("marks what a failing check holds back, not on an offline node", () => {
    const health = { resting: true, problems: [], withheld: ["docker"], answers: 0, checked_at: 1 };
    expect(offerGroups(machine({ state: "resting", health }))[0].offers[0].held).toBe(true);
    expect(offerGroups(machine({ state: "offline", health }))[0].offers[0].held).toBe(false);
  });
  it("says in one line what it runs and how much more there is", () => {
    expect(offersLine(machine({ capabilities: ["linux", "docker", "cache-npm", "gpu"] }))).toBe("Linux, Docker and 2 more");
    expect(offersLine(machine({ capabilities: ["linux"] }))).toBe("Linux");
    expect(offersLine(machine({ capabilities: [] }))).toBe("");
  });
});
