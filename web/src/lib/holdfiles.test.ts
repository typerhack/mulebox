import { describe, expect, it } from "vitest";

import { covers, filesView, leftOut, untilText } from "./files";
import { forText, heldText, holdTime, holdWhat, quietText } from "./hold";
import type { Job, JobDetail } from "./types";

const NOW = new Date(2026, 11, 1, 14, 30).getTime() / 1000;
const done = (more: Partial<JobDetail>): JobDetail =>
  ({ job_id: "job-01EXAMPLEF1LE01", state: "finished", kind: "job", outcome: "failed", ...more });

describe("a job's kept files", () => {
  const job = done({
    keep: ["playwright-report/", "test-results/**/*.png", "test-results/**/trace.zip", "coverage/lcov.info"],
    files: { count: 23, bytes: 187_300_000, left_out_count: 2, left_out: [
      "test-results/cart-chromium/trace.zip: past keep_files_max (200.0 MB)", "coverage/lcov.info: matches nothing"] },
    files_pack: { days: 7, until: NOW + 6 * 86400, bytes: 61_200_000 },
  });

  it("reads a left-out line and tells which entry asked for it", () => {
    expect(leftOut("a: b/trace.zip: past keep_files_max (200.0 MB)")).toEqual(
      { path: "a: b/trace.zip", why: "past keep_files_max (200.0 MB)", kind: "cap" });
    expect(covers("test-results/**/trace.zip", "test-results/cart-chromium/trace.zip")).toBe(true);
    expect(covers("test-results/**/*.png", "test-results/cart-chromium/trace.zip")).toBe(false);
    expect(covers("playwright-report/", "playwright-report/data/a.json")).toBe(true);
    expect(covers("coverage/*.info", "coverage/sub/lcov.info")).toBe(false);
  });

  it("gives each entry what is known of it, and no number that was not reported", () => {
    const view = filesView(job, NOW)!;
    expect(view.entries.map((row) => row.gave)).toEqual(["kept", "kept", "some", "nothing"]);
    expect(view.entries[2].left[0].kind).toBe("cap");
    expect(view.others).toEqual([]);
    expect([view.note, view.pack]).toEqual(["23 kept, 187.3 MB", "here"]);
    expect(view.href).toBe("/api/jobs/job-01EXAMPLEF1LE01/files.tar.gz");
    expect(view.command).toBe("mulebox fetch job-01EXAMPLEF1LE01");
    expect(untilText(view.until!, NOW).left).toBe("6 days left");
  });

  it("tells a pack that went after its days from one that never came, and from none kept", () => {
    const pack = (until: number) => ({ days: 7, until, bytes: null });
    expect(filesView({ ...job, files_pack: pack(NOW - 60) }, NOW)!.pack).toBe("gone");
    expect(filesView({ ...job, files_pack: pack(NOW + 60) }, NOW)!.pack).toBe("lost");
    expect(filesView({ ...job, files: { count: 0, left_out: ["coverage/lcov.info: matches nothing"], left_out_count: 1 } }, NOW)!.pack).toBe("none");
    expect(filesView({ ...job, state: "running", files: null }, NOW)!.pack).toBe("wait");
    expect(filesView(done({}), NOW)).toBeNull();
  });

  it("does not call an entry kept when the list of what was left out is cut", () => {
    const cut = filesView({ ...job, files: { ...job.files, left_out_count: 60 } }, NOW)!;
    expect(cut.unnamed).toBe(58);
    expect(cut.entries[0].gave).toBe("unknown");
  });
});

describe("a hold", () => {
  const hold = (more: Partial<Job> = {}): Job =>
    ({ job_id: "job-01EXAMPLEH0LD01", kind: "hold", state: "running", client: "dev-1", pinned_worker: "build-1",
       started_at: NOW - 1800, hold: { slots: 0, for_s: 7200, until: NOW + 5400 }, ...more });

  it("says how much it takes and for how long", () => {
    expect(holdWhat(hold())).toBe("the whole node");
    expect(holdWhat(hold({ hold: { slots: 2 } }))).toBe("2 slots");
    expect([forText(7200), forText(5400), forText(2700), forText(null)]).toEqual(["2h", "1h 30m", "45m", null]);
  });

  it("measures the time used of its limit", () => {
    expect(holdTime(hold(), 1800)).toEqual({ used: 25, left: 5400 });
    expect(holdTime(hold(), 9000)).toEqual({ used: 100, left: 0 });
    expect(holdTime(hold({ state: "queued", started_at: null }), 0)).toBeNull();
  });

  it("warns once its dev machine went quiet, counting on", () => {
    expect(quietText(hold(), 0)).toBeNull();
    const quiet = hold({ hold: { slots: 0, quiet_since: NOW - 70, quiet_s: 70, ends_at: NOW + 50 } });
    expect(quietText(quiet, 0)).toBe("No word from dev-1 for 1m 10s. The hold ends in 50s unless it answers.");
    expect(quietText(quiet, 10)).toContain("ends in 40s");
  });

  it("says who holds a machine's slots", () => {
    expect(heldText({ slots: 2, held_slots: 0 })).toBeNull();
    expect(heldText({ slots: 2, held_slots: 2, held: { job_id: "j", client: "dev-1" } })).toBe("Held by dev-1");
    expect(heldText({ slots: 2, held_slots: 1, held: { job_id: "j", client: "dev-1" } })).toBe("1 slot held by dev-1");
  });
});
