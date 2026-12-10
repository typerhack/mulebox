import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { heldServer, reply } from "../../lib/heldServer.testing";
import type { Pause } from "../../lib/pauses";
import type { Job, Machine } from "../../lib/types";
import { machinesStore, queueStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { WaitRow } from "../jobs/JobCard";
import { MachinesBox } from "../top/MachinesBox";
import { StopsLine } from "../notices/StopsLine";
import { OpenNotices, group, resetNotices } from "../notices/testing";

const NOW = Date.now() / 1000;
const job = (id: string, more: Partial<Job> = {}): Job =>
  ({ job_id: id, project: "example-app", job: "check", state: "queued", kind: "job", section: "queued", ...more });
const machine = (more: Partial<Machine> = {}): Machine =>
  ({ name: "build-2", state: "draining", slots: 2, free_slots: 0, capabilities: [], jobs: [], ...more });
const APP: Pause = { kind: "project", target: "example-app", why: "drill for a new feature, 3 min", at: NOW - 480, until: NOW + 1320,
  by: { agent: "Claude Code", session: "7f3a91c2e4", machine: "alice-mac", from: "example-tool" },
  who: "Claude Code (session 7f3a91c2) on alice-mac, from example-tool" };
const NODE: Pause = { kind: "machine", target: "build-2", why: null, at: NOW - 1800, until: null,
  by: { person: "alice", machine: "alice-mac" }, who: "alice on alice-mac" };
const SHOP: Pause = { kind: "job", target: "job-shop", project: "example-shop", state: "queued", why: "waiting for a fix",
  at: NOW - 300, until: null, by: { agent: "Codex", machine: "alice-mac" }, who: "Codex on alice-mac" };
const HOLD: Pause = { kind: "hold", target: "build-1", job_id: "job-hold", state: "running", holds: "the whole node",
  by: { person: "bob" }, who: "bob", why: "a benchmark", at: NOW - 60, until: null };
const UPGRADE: Pause = { kind: "upgrade", target: "build-1", job_id: "job-up", state: "queued", by: {}, who: "alice-mac",
  why: "upgrade to 1.63.0", at: NOW - 60, until: null };
const EVERY: Pause = { kind: "node", target: "every node", by: {}, who: "someone", why: "an upgrade", at: NOW - 60, until: NOW + 600 };

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  queueStore.set({ snapshot: null, at: 0 });
  machinesStore.set(null);
  resetNotices();
});

function lay(pauses: Pause[], queued: Job[] = [], token: string | null = "token", others: Machine[] = [FREE]) {
  tokenStore.set(token);
  queueStore.set({ at: performance.now(), snapshot: { now: NOW, running: [], queued, recent: [], pauses } });
  machinesStore.set({ machines: [machine({ jobs: [job("job-run", { state: "running" })] }), ...others], total: 1, online: 1, free_slots: 0 });
}
const FREE = machine({ name: "build-3", state: "available", free_slots: 2 });
// Every pause's notice, in the snapshot's order: a whole-node stop under "Stops work", the rest "To know".
const lines = () => screen.getAllByRole("listitem");
const strip = () => lines()[0].closest("div.grid") as HTMLElement;

describe("the notices of pauses", () => {
  it("is absent with no pause, and with an older server that sends none", () => {
    lay([]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    expect(screen.queryByRole("listitem")).toBeNull();
  });

  it("shows a paused project with nothing waiting: the reason, who, session, machine, folder, its end and the command", () => {
    lay([APP]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    const text = lines()[0].textContent ?? "";
    expect(text).toContain("example-app is paused.");
    expect(text).toContain("drill for a new feature, 3 min");
    expect(text).toContain("Claude Code");
    expect(within(strip()).getByTitle("Session id").textContent).toBe("7f3a91c2");
    expect(text).toContain("alice-mac");
    expect(text).toContain("run from example-tool");
    expect(text).toContain("ends by itself at");
    expect(text).toContain("No job waits for it.");
    expect(within(strip()).getByRole("button", { name: "Resume example-app" })).toBeTruthy();
  });

  it("resumes a paused project through its own route, asked twice", async () => {
    const posts: [string, unknown][] = [];
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST") posts.push([url, init.body ? JSON.parse(String(init.body)) : null]);
      return reply(url === "/api/session" ? { action_token: "token" } : { paused: false });
    }));
    lay([APP]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Resume example-app" }));
    expect(strip().textContent).toContain("Let example-app start jobs again now?");
    expect(posts).toEqual([]);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Resume now" })); });
    expect(posts).toEqual([["/api/projects/example-app/control", { action: "resume" }]]);
    expect(strip().textContent).toContain("Resumed. example-app starts jobs again.");
  });

  it("keeps the snapshot's order and says what is missing, never a blank", () => {
    lay([EVERY, UPGRADE, HOLD, NODE, APP, SHOP], [job("job-a"), job("job-up", { kind: "upgrade", waiting_for: "it installs once build-1 is free" }),
                                                   job("job-shop", { project: "example-shop", job: "integration", paused: true })]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    const said = lines().map((line) => line.textContent ?? "");
    expect(said[0]).toContain("Every node is stopped for an upgrade.");
    expect(said[1]).toContain("An upgrade of build-1 waits in line.");
    expect(said[0]).not.toContain("upgrade. an upgrade");  // nobody's reason: the title says it
    expect(said[1]).toContain("It installs once build-1 is free.");
    expect(said[2]).toContain("build-1 is held (the whole node).");
    expect(said[3]).toContain("build-2 is draining.");
    expect(said[3]).toContain("No reason given.");
    expect(said[4]).toContain("1 job waits for it.");
    expect(said[5]).toContain("example-shop / integration is paused.");
    expect(said[5]).toContain("session not known");
    // An upgrade cannot be undone from the page: no Resume on it or on the whole-node stop.
    expect(within(lines()[0]).queryByRole("button", { name: /Resume|Release/ })).toBeNull();
    expect(within(lines()[1]).queryByRole("button", { name: /Resume|Release/ })).toBeNull();
    expect(within(lines()[2]).getByRole("button", { name: "Release build-1" })).toBeTruthy();
  });

  it("stops work when it is a whole-node stop, or the pause of the last node that takes jobs; the rest is to know and can be hidden", () => {
    lay([EVERY, NODE, APP]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    expect(group("Stops work").textContent).toContain("Every node is stopped for an upgrade.");
    expect(group("To know").textContent).toContain("build-2 is draining.");
    expect(within(group("Stops work")).queryByRole("button", { name: "Hide for now" })).toBeNull();
    fireEvent.click(within(group("To know")).getAllByRole("button", { name: "Hide for now" })[0]);
    expect(group("To know").textContent).not.toContain("build-2 is draining.");
    cleanup();
    resetNotices();
    lay([NODE, APP], [], "token", []);  // build-2 is the only node
    render(<TipProvider><OpenNotices /></TipProvider>);
    expect(group("Stops work").textContent).toContain("build-2 is draining.");
    expect(group("To know").textContent).toContain("example-app is paused.");
  });

  it("keeps the pause of the last node that can take a job under Stops work while the other node rests", () => {
    const resting = machine({ name: "build-3", state: "resting", health: { resting: true, withheld: [], answers: 0, checked_at: NOW, problems: [] } });
    lay([NODE], [], "token", [resting]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    const stops = within(group("Stops work")).getAllByRole("listitem").find((row) => row.textContent?.includes("build-2 is draining."));
    expect(stops && within(stops).getByRole("button", { name: "Resume build-2" })).toBeTruthy();
    expect(stops && within(stops).queryByRole("button", { name: "Hide for now" })).toBeNull();
  });

  it("shows a new pause of a machine whose earlier pause was hidden", () => {
    lay([NODE]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    fireEvent.click(within(group("To know")).getByRole("button", { name: "Hide for now" }));
    expect(screen.queryByRole("listitem")).toBeNull();
    act(() => { lay([{ ...NODE, at: NOW - 5, why: "a disk swap" }]); });
    expect(group("To know").textContent).toContain("build-2 is draining.");
  });

  it("asks again before it resumes another node, when the stopped node in sight gives way to the next", async () => {
    const server = heldServer(() => ({ action: "resume" }));
    const second = machine({ name: "build-3", jobs: [] }), OTHER: Pause = { ...NODE, target: "build-3", at: NOW - 900 };
    lay([NODE, OTHER], [], "token", [second]);
    render(<TipProvider><StopsLine /></TipProvider>);
    const line = () => screen.getByRole("status", { name: "Stops work" });
    fireEvent.click(within(line()).getByRole("button", { name: "Resume build-2" }));
    expect(within(line()).getByRole("button", { name: "Resume now" })).toBeTruthy();
    // build-2 resumed elsewhere and drained anew: build-3's pause is the line now.
    act(() => { lay([OTHER, { ...NODE, at: NOW - 1 }], [], "token", [second]); });
    expect(line().textContent).toContain("build-3 is paused.");
    expect(within(line()).queryByRole("button", { name: "Resume now" })).toBeNull();
    expect(within(line()).getByRole("button", { name: "Resume build-3" })).toBeTruthy();
    expect(server.posts()).toHaveLength(0);
  });

  it("says a restart waits for the jobs running on its node, then that it is under way", () => {
    const RESTART: Pause = { kind: "restart", target: "build-1", job_id: "job-rs", state: "queued", by: {},
      who: "alice on build-1", why: "restart of coordinator, worker", at: NOW - 30, until: null, jobs: 1 };
    lay([RESTART], [job("job-rs", { kind: "upgrade", job: "restart",
      waiting_for: "it restarts coordinator, worker once the jobs running on build-1 end; nothing new starts there meanwhile" })]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    const said = lines()[0].textContent ?? "";
    expect(said).toContain("A restart of build-1 waits for 1 job.");
    expect(said).toContain("restart of coordinator, worker");
    expect(said).not.toContain("\u201crestart of");  // the coordinator's fact, not quoted words
    expect(said).toContain("It restarts coordinator, worker once the jobs running on build-1 end");
    expect(within(lines()[0]).queryByRole("button", { name: /Resume|Release/ })).toBeNull();  // not lifted from the page
    cleanup();
    lay([{ ...RESTART, state: "running", jobs: 0 }]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    expect(lines()[0].textContent).toContain("build-1 is restarting its services.");
    expect(lines()[0].textContent).toContain("Build-1 takes jobs again once its services are back.");
  });

  it("resumes a draining machine in two steps, Keep paused first", async () => {
    const server = heldServer(() => ({ machine: "build-2", action: "resume" }));
    lay([NODE]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Resume build-2" }));
    expect(strip().textContent).toContain("Let build-2 take jobs again now? alice set it to drain and gave no reason.");
    expect(document.activeElement?.textContent).toBe("Keep paused");
    fireEvent.click(screen.getByRole("button", { name: "Keep paused" }));
    expect(server.posts()).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Resume build-2" }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Resume now" })); });
    expect(server.posts().map((one) => [one.url, one.body])).toEqual([["/api/machines/build-2/control", { action: "resume" }]]);
    expect(strip().textContent).toContain("Resumed. build-2 takes jobs again.");
  });

  it("resumes a paused job and releases a hold through their own routes", async () => {
    const posts: [string, unknown][] = [];
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === "POST") posts.push([url, init.body ? JSON.parse(String(init.body)) : null]);
      return reply(url === "/api/session" ? { action_token: "token" } : { state: "finished" });
    }));
    lay([SHOP, HOLD], [job("job-shop", { project: "example-shop", job: "integration", paused: true })]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Resume job-shop" }));
    expect(strip().textContent).toContain("Codex paused it and may still be at it.");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Resume now" })); });
    fireEvent.click(screen.getByRole("button", { name: "Release build-1" }));
    expect(screen.getByRole("button", { name: "Keep hold" })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Release now" })); });
    expect(posts).toEqual([
      ["/api/jobs/job-shop/control", { action: "resume" }], ["/api/jobs/job-hold/release", null]]);
  });

  it("says the server's refusal and offers Resume again", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve(new Response(
      url === "/api/session" ? JSON.stringify({ action_token: "token" }) : "no such machine", { status: url === "/api/session" ? 200 : 404 }))));
    lay([NODE]);
    render(<TipProvider><OpenNotices /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Resume build-2" }));
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Resume now" })); });
    expect(screen.getByRole("alert").textContent).toBe("Not resumed. no such machine");
    expect(screen.getByRole("button", { name: "Resume build-2" })).toBeTruthy();
  });

  it("gives each line its command when the controls are off", () => {
    lay([NODE, SHOP], [], null);
    render(<TipProvider><OpenNotices /></TipProvider>);
    expect(within(strip()).queryByRole("button", { name: /^Resume/ })).toBeNull();
    expect(lines()[0].textContent).toContain("mulebox machine resume build-2");
    expect(lines()[1].textContent).toContain("mulebox resume job-shop");
  });
});

describe("a pause where it bites", () => {
  it("puts the pause mark by a draining machine's name, who and why as its name", () => {
    lay([NODE]);
    render(<TipProvider><MachinesBox panel={machinesStore.get()} shown={{ machine: null, isHost: true, samples: [] } as never} now={NOW} /></TipProvider>);
    expect(screen.getByRole("link", { name: /^Paused by alice on alice-mac\. No reason given\./ })).toBeTruthy();
  });

  it("gives a waiting job its whole sentence, after the pause mark", () => {
    const sentence = 'project example-app is paused by Claude Code (session 7f3a91c2) on alice-mac, from example-tool at 14:02: "drill"';
    lay([APP]);
    render(<TipProvider><ol><WaitRow job={job("job-a", { position: 1, waiting_for: sentence })} total={1} machineCount={1} /></ol></TipProvider>);
    expect(screen.getByRole("listitem").textContent).toContain(sentence);
    expect(screen.getByRole("img", { name: "Paused" })).toBeTruthy();
  });
});
