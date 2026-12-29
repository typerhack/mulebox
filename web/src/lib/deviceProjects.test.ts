import { describe, expect, it } from "vitest";

import { choices, found, mayWords, projectRows } from "./deviceProjects";
import type { Device, KnownProject } from "./remote";

const NOW = 1_800_000_000;
const device = { name: "alice-laptop", projects: ["example-api", "gone-from-the-node"], compose: ["example-api"] } as Device;
const known: KnownProject[] = [{ name: "tool-10", last_run: NOW - 5 }, { name: "tool-2", last_run: NOW - 9 },
  { name: "example-app", last_run: NOW - 5, away: { "alice-laptop": NOW - 60, "alice-mini": NOW } }, { name: "example-api", last_run: NOW, away: { "alice-mini": NOW } }];

describe("a device's projects", () => {
  it("has every known one and every one on its list, its own use from away first, then by name", () => {
    const rows = projectRows(device, known, NOW);
    expect(rows.map((row) => row.name)).toEqual(["example-app", "example-api", "gone-from-the-node", "tool-2", "tool-10"]);
    expect(rows[1]).toMatchObject({ on: true, compose: true, at: null, says: "never from away" });
    expect(projectRows(device, known, NOW, true)[0].name).toBe("example-api");  // a node: by its last run
  });

  it("is searched and counted, compose only for a dev machine", () => {
    const rows = projectRows(device, known, NOW);
    expect(found(rows, "off", " TOOL").map((row) => row.name)).toEqual(["tool-2", "tool-10"]);
    expect(choices(rows).map((one) => one.label)).toEqual(["All 5", "Allowed 2", "Compose 1", "Not allowed 3"]);
    expect(choices(rows, true).map((one) => one.value)).toEqual(["all", "on", "off"]);
  });

  it("is said in a few words", () => {
    expect(mayWords(device)).toBe("2 projects, compose for 1");
    expect(mayWords(device, true)).toBe("Runs 2 projects");
    expect(mayWords({ name: "new" } as Device)).toBe("No project yet");
  });
});
