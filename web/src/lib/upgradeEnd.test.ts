import { describe, expect, it } from "vitest";

import { CHECK_BOUND_S, SHOWN_S, answerOf, endingOf, lastEnded } from "./upgradeEnd";
import type { Job, Machine } from "./types";

const ended = (id: string, more: Partial<Job> = {}): Job => ({
  job_id: id, kind: "upgrade", state: "finished", outcome: "passed", section: "recent", worker: "build-1",
  branch: "1.2.0", finished_at: 1000, ...more,
});
const machine = (name: string, more: Partial<Machine> = {}): Machine =>
  ({ name, state: "available", slots: 1, free_slots: 1, capabilities: [], jobs: [], ...more });

describe("how the last upgrade ended", () => {
  it("is the upgrade that ended last, not cancelled, dismissed or long ago", () => {
    const recent = [ended("a", { finished_at: 900 }), ended("b"), ended("c", { finished_at: 1100, outcome: "cancelled" }),
                    ended("d", { finished_at: 1200, kind: "job" }), ended("e", { finished_at: 1150, job: "restart" })];
    expect(lastEnded(recent, 1300)?.job_id).toBe("b");
    expect(lastEnded(recent, 1300, new Set(["b"]))?.job_id).toBe("a");
    expect(lastEnded(recent, 1000 + SHOWN_S)?.job_id).toBeUndefined();
  });

  it("keeps the upgrade it follows after the queue's last 20 dropped it", () => {
    expect(lastEnded([], 1300, new Set(), [ended("b")])?.job_id).toBe("b");
    expect(lastEnded([ended("b", { outcome: "failed" })], 1300, new Set(), [ended("b")])?.outcome).toBe("failed");
  });

  it("says upgraded only once the dashboard's own node answered as the new version after it ended", () => {
    const job = ended("b"), machines = [machine("build-1", { host: true })];
    expect(endingOf(job, answerOf(job, machines, {}, 50)).kind).toBe("checking");
    expect(endingOf(job, answerOf(job, machines, { version: "1.2.0", ok: true, at: 40 }, 50)).kind).toBe("checking");
    expect(endingOf(job, answerOf(job, machines, { version: "1.2.0", ok: true, at: 60 }, 50)).kind).toBe("upgraded");
    expect(endingOf(job, answerOf(job, machines, { version: "1.1.0", ok: true, at: 60 }, 50))).toMatchObject({ kind: "differs", answers: "1.1.0" });
    expect(endingOf(job, answerOf(job, machines, { version: "1.2.0", at: 60 }, 50)).kind).toBe("differs");  // `ok` must be said
  });

  it("checks nothing before the machine list has come, nor a node against the dashboard's answer", () => {
    const job = ended("b"), health = { version: "1.2.0", ok: true, at: 60 };
    expect(answerOf(job, null, health, 50)).toBeNull();
    expect(answerOf(job, [machine("coord", { host: true })], health, 50)).toBeNull();
  });

  it("reads another node from the version it reported after the row ended", () => {
    const job = ended("b", { started_at: 950 });
    const machines = [machine("coord", { host: true }), machine("build-1", { version: "1.1.0", last_seen: 990 })];
    expect(endingOf(job, answerOf(job, machines, {}, 0)).kind).toBe("checking");  // the old version, before the end
    machines[1].version = "1.2.0";  // reported after its install began, before the row ended: no later event
    expect(endingOf(job, answerOf(job, machines, {}, 0)).kind).toBe("upgraded");
    machines[1].last_seen = 940;
    expect(endingOf(job, answerOf(job, machines, {}, 0)).kind).toBe("checking");
    machines[1].last_seen = 1010;
    expect(endingOf(job, answerOf(job, machines, {}, 0)).kind).toBe("upgraded");
    machines[1].state = "offline";
    expect(endingOf(job, answerOf(job, machines, {}, 0)).kind).toBe("differs");
  });

  it("tells a failed upgrade from one let go at its limit", () => {
    expect(endingOf(ended("b", { outcome: "failed" }), null).kind).toBe("failed");
    expect(endingOf(ended("b", { outcome: "interrupted" }), null).kind).toBe("lost");
  });

  it("says plainly, past its bound, that a node has not answered as the new version", () => {
    const job = ended("b"), machines = [machine("build-1", { version: "1.1.0", last_seen: 990 })];
    const answer = answerOf(job, machines, {}, 0);  // reported before the end, and never since
    expect(endingOf(job, answer, CHECK_BOUND_S).kind).toBe("checking");
    expect(endingOf(job, answer, CHECK_BOUND_S + 1)).toMatchObject({ kind: "unconfirmed", answers: "1.1.0" });
    expect(endingOf(job, answerOf(job, [machine("build-1", { version: "1.2.0", last_seen: 1010 })], {}, 0),
                    CHECK_BOUND_S + 1).kind).toBe("upgraded");
  });
});
