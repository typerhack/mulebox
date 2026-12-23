import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { FarNode, RemoteBody } from "../../lib/remote";
import { devicesGroup, fold, homeFlow, homeNodes, homeSays, nodesGroup } from "../../lib/remoteBoard";
import type { Job, Machine, QueueSnapshot } from "../../lib/types";
import { activeRows } from "../../lib/remoteActive";
import { TipProvider } from "../../ui/Tip";
import { RouteBoard } from "./RouteBoard";

const NOW = 1_800_000_000;
const dev = (name: string, last_used = NOW - 60) => ({ name, state: "trusted" as const, last_used, trust_ends: NOW + 9e6 });
const far = (name: string, more: Partial<FarNode> = {}): FarNode => ({ ...dev(name), online: true, last_seen: NOW, slots: 2, jobs: [], ...more });
const running = (more = {}) => ({ job_id: "j9", project: "shop", job: "build", started_at: NOW - 252, snapshot: null, log: null, ...more });
const body = (more: Partial<RemoteBody> = {}): RemoteBody => ({
  installed: true, devices: [dev("dev-1"), dev("dev-2")], nodes: [far("office-1")], far: { on: true, since: NOW - 99 }, relay: "wss://m.example.com", route: null,
  away: { on: true, until: NOW + 3600 },
  service: { running: true, at: NOW, connected: true, connected_since: NOW - 600, sessions: [{ device: "dev-1", since: NOW - 60 }, { device: "office-1" }] }, ...more,
});
const DOWN = { running: true, at: NOW, connected: false, last_error: "connection refused" };
const sending = (more = {}): QueueSnapshot => ({ now: NOW, running: [], recent: [], queued: [{ job_id: "j1", state: "uploading", project: "shop", job: "check",
  transfer: { kind: "upload", device: "dev-1", bytes: 41e6, total: 96e6, bytes_s: 1e6, state: "moving", quiet_s: 1, ...more } } as unknown as Job] }) as QueueSnapshot;

afterEach(() => { cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); });

describe("a dev machine's line", () => {
  it("moves with its upload, and not while no byte comes", () => {
    const [row, other] = devicesGroup(body(), sending(), NOW).rows;
    expect(row).toMatchObject({ names: ["dev-1"], state: "move", word: "Uploading a snapshot", flow: "home", job: { href: "#/job/j1", label: "shop, check" } });
    expect(other).toMatchObject({ state: "off", word: "Not connected" });
    expect(devicesGroup(body(), sending({ quiet_s: 45 }), NOW).rows[0]).toMatchObject({ state: "warn", word: "Stalled", more: "no bytes for 45 s" });
    expect(devicesGroup(body(), sending({ quiet_s: 45 }), NOW).rows[0].flow).toBeUndefined();
    expect(devicesGroup(body(), sending({ kind: "download" }), NOW).rows[0].flow).toBe("away");
  });

  it("says it stands idle, and nothing it cannot know while the relay is out of reach", () => {
    expect(devicesGroup(body(), null, NOW).rows[0].more).toMatch(/^idle, since /);
    const [row, other] = devicesGroup(body({ service: DOWN }), sending({ state: "dropped", quiet_s: 9 }), NOW).rows;
    expect(row).toMatchObject({ state: "unknown", word: "Not known", more: expect.stringContaining("goes on by itself when the relay is back") });
    expect(other.more).toBe("home sees no one while the relay is out of reach");
  });

  it("is one row for all while away mode is off", () => {
    expect(devicesGroup(body({ away: { on: false } }), null, NOW).rows).toMatchObject([{ names: ["dev-1", "dev-2"], word: "Not connected", state: "off" }]);
  });
});

describe("a node in another place", () => {
  const row = (node: FarNode, more: Partial<RemoteBody> = {}) => nodesGroup(body({ nodes: [node], ...more }), NOW).rows[0];
  it("moves while its snapshot goes out or its log comes in, and stands still in a quiet job", () => {
    expect(row(far("office-1", { jobs: [running({ snapshot: { bytes: 1e6, total: 4e6, quiet_s: 0 } })] }))).toMatchObject({ word: "Taking a snapshot", flow: "away" });
    expect(row(far("office-1", { jobs: [running({ log: { bytes: 5000, quiet_s: 2 } })] }))).toMatchObject({ word: "Sending a job's log", flow: "home", more: "running 4m 12s" });
    const quiet = row(far("office-1", { jobs: [running({ log: { bytes: 5000, quiet_s: 40 } })] }));
    expect(quiet).toMatchObject({ word: "Running a job", state: "up" });
    expect(quiet.flow).toBeUndefined();
  });
  it("says free, offline, never here, not let in and not known", () => {
    expect(row(far("office-1"))).toMatchObject({ word: "Connected", more: "free, 2 slots" });
    expect(row(far("office-1", { online: false, last_seen: NOW - 10800 })).word).toBe("Offline");
    expect(row(far("office-1", { online: undefined, last_seen: undefined })).more).toBe("paired, not here yet");
    expect(row(far("office-1"), { far: { on: false } }).word).toBe("Not let in");
    expect(row(far("office-1", { jobs: [running()] }), { service: DOWN }).more).toContain("its job runs on");
  });
  it("is no idle device under Active now", () => {
    expect(activeRows(null, body()).map((one) => one.device)).toEqual(["dev-1"]);
  });
});

describe("the whole board", () => {
  it("folds idle ones past two, and never one that moves", () => {
    const nodes = ["a", "b", "c"].map((name) => far(name));
    const rows = nodesGroup(body({ nodes: [far("office-1", { jobs: [running({ log: { bytes: 1, quiet_s: 0 } })] }), ...nodes] }), NOW).rows;
    expect(fold(rows).map((one) => one.names.join())).toEqual(["office-1", "a,b,c"]);
    expect(fold(rows.slice(0, 3))).toHaveLength(3);
  });

  it("sums the one link home has, and lists only the nodes at home there", () => {
    const rows = [...devicesGroup(body(), sending(), NOW).rows, ...nodesGroup(body(), NOW).rows];
    expect(homeFlow(rows)).toBe("home");
    expect(homeSays(body(), rows, NOW)).toBe("Taking dev-1's files.");
    expect(homeSays(body({ away: { on: false }, far: { on: false } }), [], NOW)).toBe("Reached from home only.");
    const machine = (name: string, jobs: Partial<Job>[] = []) => ({ name, state: "online", slots: 2, free_slots: 2, capabilities: [], jobs }) as unknown as Machine;
    expect(homeNodes([machine("home-1", [{ project: "shop", job: "check", via_relay: "dev-1" }]), machine("office-1"), machine("home-2")], body()))
      .toEqual([{ name: "home-1", says: "shop, check, from dev-1" }, { name: "home-2", says: "Free, 2 slots" }]);
  });

  it("asks once before nodes are cut off, and turning on is a command", async () => {
    tokenStore.set("token");
    const sent: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => { if (init?.method === "POST") sent.push(url); return new Response(JSON.stringify(body())); }));
    const board = (more: Partial<RemoteBody> = {}) => <TipProvider><RouteBoard body={body(more)} node="home-1" machines={[]} now={NOW} can /></TipProvider>;
    const { rerender } = render(board());
    const nodes = within(screen.getByRole("region", { name: "Nodes in other places" }));
    await act(async () => { fireEvent.click(nodes.getByRole("button", { name: "Turn off" })); });
    expect(sent).toEqual([]);
    await act(async () => { fireEvent.click(nodes.getByRole("button", { name: "Turn off now" })); });
    expect(sent).toEqual(["/api/remote/nodes-off"]);
    rerender(board({ far: { on: false } }));
    expect(nodes.getByText("mulebox remote nodes on")).toBeTruthy();
  });
});
