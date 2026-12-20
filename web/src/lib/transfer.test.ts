import { describe, expect, it } from "vitest";

import { sendingOf, transferView } from "./transfer";
import type { Transfer } from "./types";

const MB = 1e6;
const moving = (more: Partial<Transfer> = {}): Transfer => ({
  kind: "upload", device: "alice-laptop", bytes: 12.4 * MB, total: 40.2 * MB, bytes_s: 96_000,
  resumes: 0, state: "moving", quiet_s: 0, ...more });

describe("transferView", () => {
  it("words a moving upload with its share, speed and time left", () => {
    const view = transferView(moving({ resumes: 1 }))!;
    expect(view).toMatchObject({ up: true, word: "Sending", amount: "12.4 of 40.2 MB", speed: "96.0 KB/s",
                                 phase: "moving", resumes: 1, quiet: null });
    expect(view.share).toBeCloseTo(30.8, 1);
    expect(view.left).toBe("4m 49s");  // 27.8 MB at 96 KB/s
  });

  it("calls a moving one with no byte for 30 s stalled, with no speed or time left", () => {
    expect(transferView(moving({ quiet_s: 34 }))).toMatchObject({ phase: "stalled", quiet: "34 s", speed: null, left: null });
    expect(transferView(moving({ quiet_s: 29 }))!.phase).toBe("moving");
  });

  it("keeps the node's dropped and done, and a start with no speed yet", () => {
    expect(transferView(moving({ state: "dropped", quiet_s: 95 }))).toMatchObject({ phase: "dropped", quiet: "1m 35s" });
    expect(transferView(moving({ state: "done", bytes: 40.2 * MB }))!.phase).toBe("done");
    expect(transferView(moving({ bytes_s: null }))).toMatchObject({ phase: "started", speed: null });
  });

  it("says a delta and a fetch by their own words, and a whole not known", () => {
    expect(transferView(moving({ kind: "delta" }))!.word).toBe("Sending changed files");
    const fetch = transferView(moving({ kind: "download", total: null }))!;
    expect(fetch).toMatchObject({ up: false, word: "Fetching", share: null, amount: "12.4 MB so far", left: null });
  });

  it("leaves a fetch out of the waiting list", () => {
    expect(sendingOf(moving({ kind: "download" }))).toBeNull();
    expect(sendingOf(null)).toBeNull();
    expect(sendingOf(moving())!.up).toBe(true);
  });
});
