import { describe, expect, it } from "vitest";

import { SILENT_FLOOR_S, gapOf } from "./restart";
import type { Job } from "./types";

const upgrade = (more: Partial<Job> = {}): Job => ({
  job_id: "u-1", kind: "upgrade", state: "running", section: "running", worker: "build-1", branch: "1.2.0",
  upgrade_usual: { runs: 3, job_s: 90, stages: { restart: 20 } }, ...more,
});

describe("an upgrade card while the page cannot hear the coordinator", () => {
  it("says nothing while connected", () => {
    expect(gapOf(upgrade(), null, "build-1", 1000)).toBeNull();
  });

  it("is a restart at first, then silence past four usual restarts or two minutes", () => {
    expect(gapOf(upgrade(), 1000, "build-1", 1030)).toMatchObject({ kind: "restarting", quiet_s: 30, restart_s: 20 });
    expect(gapOf(upgrade(), 1000, "build-1", 1000 + SILENT_FLOOR_S + 1)?.kind).toBe("silent");
    const slow = upgrade({ upgrade_usual: { stages: { restart: 60 } } });
    expect(gapOf(slow, 1000, "build-1", 1200)?.kind).toBe("restarting");
    expect(gapOf(slow, 1000, "build-1", 1241)?.kind).toBe("silent");
  });

  it("says no restart for another node, a waiting row or another job", () => {
    expect(gapOf(upgrade(), 1000, "build-2", 1030)).toBeNull();
    expect(gapOf(upgrade({ state: "queued", section: "queued" }), 1000, "build-1", 1030)).toBeNull();
    expect(gapOf(upgrade({ kind: "job" }), 1000, "build-1", 1030)).toBeNull();
    expect(gapOf(upgrade(), 1000, null, 1030)?.node).toBe("build-1");  // which node is the dashboard's unknown
  });
});
