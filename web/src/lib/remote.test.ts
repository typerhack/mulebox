import { describe, expect, it } from "vitest";

import { awayWords, formerDevices, hostOf, noteOf, relayLink, remoteChanges, sortDevices, trustWords,
         type Device, type RemoteBody } from "./remote";
import { activeCount, activeRows, idleFor, logsLive } from "./remoteActive";
import type { Job, QueueSnapshot } from "./types";

const NOW = 1_800_000_000;
const DAY = 86400;
const body = (more: Partial<RemoteBody> = {}): RemoteBody => ({
  installed: true, devices: [], relay: "wss://m.example.com", route: null,
  away: { on: true, until: NOW + 3600, set_by: "alice-laptop" },
  limits: { sessions: 8, uploads: 2, upload_bytes: 2e9, watches: 8, queued_jobs: 20 },
  service: { running: true, at: NOW - 5, connected: true, connected_since: NOW - 600, last_error: null, sessions: [] },
  ...more,
});
const device = (more: Partial<Device> = {}): Device => ({ name: "alice-laptop", state: "trusted", trust_ends: NOW + 40 * DAY, ...more });

describe("the route's links", () => {
  it("says the relay connected, unreachable, connecting, not dialled and unknown", () => {
    expect(relayLink(body(), NOW)).toMatchObject({ look: "on", word: "Connected" });
    expect(relayLink(body({ service: { running: true, at: NOW, connected: false, last_error: "502 from m.example.com" } }), NOW))
      .toEqual({ look: "down", word: "Unreachable", more: "502 from m.example.com" });
    expect(relayLink(body({ service: { running: true, at: NOW, connected: false } }), NOW).word).toBe("Connecting");
    expect(relayLink(body({ away: { on: false } }), NOW).word).toBe("Not dialled");
    expect(relayLink(body({ away: { on: false }, far: { on: true } }), NOW).word).toBe("Connected");
    expect(relayLink(body({ service: { running: true, at: NOW - 31, connected: true } }), NOW).word).toBe("Status unknown");
    expect(relayLink(body({ service: null }), NOW).more).toBe("the gateway's service has not reported");
  });

  it("names the relay's host and away mode's time", () => {
    expect(hostOf("wss://m.example.com/relay")).toBe("m.example.com");
    expect(hostOf("wss://m.example.com:443")).toBe("m.example.com");
    expect(hostOf("wss://m.example.com:8443")).toBe("m.example.com:8443");
    expect(hostOf(null)).toBeNull();
    expect(noteOf(body({ away: { on: false } }), NOW)).toBe("LAN only");
    expect(noteOf(body({ away: { on: false }, far: { on: true } }), NOW)).toBe("Nodes in other places let in");
    expect(noteOf(body(), NOW)).toMatch(/^Away until \d/);
    expect(awayWords(body(), NOW).left).toBe("1h 00m left");
    expect(awayWords(body({ away: { on: false } }), NOW)).toEqual({ title: "Away mode is off", left: null });
  });
});

describe("a device's trust", () => {
  it("warns within a week, and says revoked and expired ones with why", () => {
    expect(trustWords(device(), NOW)).toMatchObject({ soon: false, text: expect.stringMatching(/^Trusted until .+, or 30 days unused$/) });
    expect(trustWords(device({ trust_ends: NOW + 3 * DAY - 60 }), NOW)).toMatchObject({ soon: true, text: expect.stringMatching(/^Trust ends in 3 days, on /) });
    expect(trustWords(device({ trust_ends: NOW + 1 * DAY - 60 }), NOW).text).toMatch(/^Trust ends in 1 day, on /);
    expect(trustWords(device({ state: "revoked", revoked_at: NOW - DAY, revoked_why: "lost" }), NOW).text).toMatch(/^Revoked .+: lost$/);
    expect(trustWords(device({ state: "expired" }), NOW).text).toMatch(/^Trust ended .+\. Pair it again at home\.$/);
  });

  it("lists trusted devices by last use, then the others", () => {
    const { trusted, gone } = sortDevices([device({ name: "a", last_used: 1 }), device({ name: "b", state: "revoked" }), device({ name: "c", last_used: 5 })]);
    expect(trusted.map((d) => d.name)).toEqual(["c", "a"]);
    expect(gone.map((d) => d.name)).toEqual(["b"]);
  });

  it("puts the earlier pairings of one device under its name, the latest let go first", () => {
    const former = formerDevices([device(), device({ state: "revoked", revoked_at: 5 }), device({ name: "old", state: "revoked", revoked_at: 9 }),
                                  device({ state: "revoked", revoked_at: 7 })]);
    expect(former.map((f) => [f.name, f.trusted, f.rows.map((r) => r.revoked_at)])).toEqual([["old", false, [9]], ["alice-laptop", true, [7, 5]]]);
  });
});

describe("the rest", () => {
  it("keeps only remote access's changes in the history", () => {
    const rows = remoteChanges([
      { id: "1", setting: "max_size", new: "9GB", by: null, at: NOW },
      { id: "2", setting: "away", new: "off", by: "the owner on the dashboard", at: NOW - 10 },
      { id: "3", setting: "away", new: String(NOW + 60), by: "alice-laptop", at: NOW - 20 },
    ], NOW);
    expect(rows.map((r) => [r.id, r.on, r.title.split(" until")[0]])).toEqual([["2", false, "Away mode off"], ["3", true, "Away mode on"]]);
  });

  it("gives a row per moving transfer and an idle row per connected device with none", () => {
    const moving = { kind: "upload", device: "alice-laptop", bytes: 10, total: 100, bytes_s: 5, state: "moving" } as const;
    const snapshot = { now: NOW, running: [], recent: [{ job_id: "j2", state: "finished", transfer: { ...moving, state: "done" } } as Job],
      queued: [{ job_id: "j1", state: "uploading", transfer: moving } as Job] } as QueueSnapshot;
    const sessions = [{ device: "alice-laptop", since: NOW - 30 }, { device: "alice-mini", since: NOW - 185 }, { device: "alice-mini" }];
    const rows = activeRows(snapshot, body({ service: { running: true, at: NOW, connected: true, sessions } }));
    expect(rows.map((r) => [r.kind, r.device])).toEqual([["transfer", "alice-laptop"], ["idle", "alice-mini"]]);
    expect(activeCount(rows)).toBe("2 devices, 1 transfer");
    expect(idleFor(NOW - 185, NOW)).toBe("for 3m 05s, nothing moving");
    expect(idleFor(null, NOW)).toBe("nothing moving");
  });

  it("shows a device following logs in place of its idle row, beside its transfers", () => {
    const moving = { kind: "upload", device: "alice-laptop", bytes: 10, total: 100, bytes_s: 5, state: "moving" } as const;
    const snapshot = { now: NOW, running: [], recent: [], queued: [{ job_id: "j1", state: "uploading", transfer: moving } as Job] } as QueueSnapshot;
    const sessions = [{ device: "alice-laptop" }, { device: "alice-mini" }, { device: "alice-desktop" }];
    const held = [{ device: "alice-laptop", uploads: 1, watches: 1 }, { device: "alice-mini", uploads: 0, watches: 3 }, { device: "alice-desktop", uploads: 0, watches: 0 }];
    const rows = activeRows(snapshot, body({ service: { running: true, at: NOW, connected: true, sessions, held } }));
    expect(rows.map((r) => [r.kind, r.device])).toEqual([
      ["transfer", "alice-laptop"], ["watching", "alice-laptop"], ["watching", "alice-mini"], ["idle", "alice-desktop"]]);
    expect(logsLive(1)).toBe("1 log live");
    expect(logsLive(3)).toBe("3 logs live");
  });
});
