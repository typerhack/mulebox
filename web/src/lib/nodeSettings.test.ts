import { describe, expect, it } from "vitest";

import { asSuggested, changes, rowOf, unsent, type NodeSettings } from "./nodeSettings";

const view = (more: Partial<NodeSettings> = {}): NodeSettings => ({
  worker: "build-2", online: true, applies: true, editable: true, error: null,
  current: { slots: 2, dev: false }, pending: null,
  suggested: { slots: 4, reason: "16 cores and 34.4 GB of memory" }, ...more,
});

describe("a node's settings", () => {
  it("call an edit unsaved, and only a saved change pending", () => {
    expect(rowOf(view(), {}, "slots")).toEqual({ now: 2, yours: 2, mark: null });
    expect(rowOf(view(), { slots: 3 }, "slots")).toEqual({ now: 2, yours: 3, mark: "unsaved" });
    const waiting = view({ pending: { slots: 3 } });
    expect(rowOf(waiting, {}, "slots")).toEqual({ now: 2, yours: 3, mark: "pending" });
    expect(rowOf(waiting, { slots: 3 }, "slots").mark).toBe("pending");
    expect(rowOf(waiting, { slots: 5 }, "slots")).toEqual({ now: 2, yours: 5, mark: "unsaved" });
    expect(rowOf(waiting, {}, "dev")).toEqual({ now: false, yours: false, mark: null });
  });

  it("send only what differs from what was last sent", () => {
    expect(changes(view(), {})).toEqual({});
    expect(changes(view(), { slots: 2, dev: true })).toEqual({ dev: true });
    expect(changes(view({ pending: { slots: 3 } }), { slots: 2 })).toEqual({ slots: 2 });
    expect(changes(view({ pending: { slots: 3 } }), { slots: 3 })).toEqual({});
  });

  it("take the suggestion as fixed values, with no slots before the node reported", () => {
    expect(asSuggested(view())).toEqual({ slots: 4, dev: false });
    expect(asSuggested(view({ suggested: null }))).toEqual({ dev: false });
  });

  it("take the disk suggestions the node reports, and none an older node lacks", () => {
    const disk = { keep_free: "20%", unused_days: 3, keep_latest: false, idle_days: 9 };
    const defaults = { keep_free: "10%", unused_days: 7, keep_latest: true, idle_days: 14,
                       auto_clean: true, docker_clean: true, max_size: "OFF" };
    expect(asSuggested(view({ current: { slots: 2, dev: false, ...disk }, defaults })))
      .toEqual({ slots: 4, dev: false, keep_free: "10%", unused_days: 7, keep_latest: true, idle_days: 14 });
    expect(asSuggested(view({ current: { slots: 2, dev: false, ...disk, auto_clean: false, docker_clean: false,
                                         max_size: "80GB" }, defaults })))
      .toEqual({ slots: 4, dev: false, ...defaults });
  });

  it("show nothing to run with for a node that has not reported", () => {
    expect(rowOf(view({ applies: false, current: null }), {}, "slots")).toEqual({ now: null, yours: null, mark: null });
  });

  it("forgets only the edits a save sent, and keeps one changed since", () => {
    expect(unsent({ slots: 3, dev: true }, { slots: 3 })).toEqual({ dev: true });
    expect(unsent({ slots: 5 }, { slots: 3 })).toEqual({ slots: 5 });
    expect(unsent({ slots: 3 }, { slots: 3 })).toEqual({});
  });
});
