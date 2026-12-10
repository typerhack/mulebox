import { describe, expect, it } from "vitest";

import { CARRY_MS, carry, takeCarried } from "./carry";
import type { Job, QueueSnapshot } from "./types";

const snapshot: QueueSnapshot = { now: 100, running: [], queued: [], recent: [] };

describe("the view a page carries across its reload after an upgrade", () => {
  it("is read once, as it was carried", () => {
    carry({ snapshot, age_ms: 1500, heard: 9000, scroll: 640, saved: 10_000 });
    expect(takeCarried(sessionStorage, 12_000)).toEqual({ snapshot, age_ms: 1500, heard: 9000, scroll: 640, saved: 10_000, followed: [] });
    expect(takeCarried(sessionStorage, 12_000)).toBeNull();
  });

  it("is dropped when old, or not a queue", () => {
    carry({ snapshot, age_ms: 0, heard: 0, scroll: 0, saved: 10_000 });
    expect(takeCarried(sessionStorage, 10_000 + CARRY_MS)).toBeNull();
    sessionStorage.setItem("mulebox-carried-view", "{not json");
    expect(takeCarried(sessionStorage, 0)).toBeNull();
    sessionStorage.setItem("mulebox-carried-view", JSON.stringify({ snapshot: {}, saved: 1 }));
    expect(takeCarried(sessionStorage, 2)).toBeNull();
  });

  it("carries the ended upgrade the page follows, and nothing in its place when there is none", () => {
    const job: Job = { job_id: "u-1", kind: "upgrade", state: "finished" };
    carry({ snapshot, age_ms: 0, heard: 0, scroll: 0, saved: 10_000, followed: [job] });
    expect(takeCarried(sessionStorage, 10_001)?.followed).toEqual([job]);
    sessionStorage.setItem("mulebox-carried-view", JSON.stringify({ snapshot, saved: 10_000, followed: "no" }));
    expect(takeCarried(sessionStorage, 10_001)?.followed).toEqual([]);
  });
});
