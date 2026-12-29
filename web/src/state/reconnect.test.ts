// The page across a restart of the coordinator (M32.5): the queue it last heard stays, with the
// time it last heard; a reopening on a new version or build reloads, carrying the view along.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Job, QueueSnapshot } from "../lib/types";

const reloads = vi.fn();
vi.mock("../lib/upgraded", async (real) => ({
  ...(await real<typeof import("../lib/upgraded")>()),
  reloadWhenFree: (reload: () => void) => { reloads(reload); return () => undefined; },
}));

type Listener = (event: MessageEvent<string>) => void;
class Source {
  static last: Source;
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  readyState = 0;
  listeners = new Map<string, Listener[]>();
  constructor() { Source.last = this; }
  addEventListener(name: string, listener: Listener) { this.listeners.set(name, [...(this.listeners.get(name) ?? []), listener]); }
  close() {}
  send(name: string, data: unknown) {
    for (const listener of this.listeners.get(name) ?? []) listener(new MessageEvent(name, { data: JSON.stringify(data) }));
  }
}

const queue: QueueSnapshot = { now: 1000, running: [{ job_id: "u-1", kind: "upgrade", state: "running", branch: "1.2.0" }],
                               queued: [], recent: [] };
let served = { version: "1.1.0", page: '<script type="module" src="/app/assets/index-A.js"></script>', health: 200 };
const answer = (url: string) => (url === "/healthz" ? new Response(JSON.stringify({ ok: true, version: served.version }), { status: served.health })
  : url === "/" ? new Response(served.page, { status: 200 })
  : url === "/api/queue" ? new Response(JSON.stringify(queue), { status: 200 }) : new Response("{}", { status: 200 }));

const storage = window.sessionStorage;

beforeEach(() => {
  vi.resetModules();
  vi.useFakeTimers();
  vi.stubGlobal("EventSource", Source);
  vi.stubGlobal("fetch", vi.fn(async (url: string) => answer(url)));
  document.head.innerHTML = '<script type="module" src="/app/assets/index-A.js"></script>';
});
afterEach(() => {
  vi.unstubAllGlobals(); vi.useRealTimers(); reloads.mockReset(); sessionStorage.clear();
  served = { version: "1.1.0", page: '<script type="module" src="/app/assets/index-A.js"></script>', health: 200 };
});

async function opened() {
  const live = await import("./live");
  const stop = live.startLive();
  Source.last.onopen?.();
  await vi.advanceTimersByTimeAsync(0);
  Source.last.send("queue", queue);
  return { live, stop };
}

describe("a page across a restart of the coordinator", () => {
  it("keeps the queue it last heard and when, while it reconnects", async () => {
    const { live, stop } = await opened();
    const heard = Date.now();
    await vi.advanceTimersByTimeAsync(3000);
    Source.last.onerror?.();
    expect(live.connStore.get()).toMatchObject({ state: "lost", text: "Reconnecting", heard });
    expect(live.queueStore.get().snapshot).toEqual(queue);
    await vi.advanceTimersByTimeAsync(30_000);  // retried, still the time from before the loss
    expect(live.connStore.get().heard).toBe(heard);
    stop();
  });

  it("asks why there is no queue, only while it has none, and tells an ended server from one that answers", async () => {
    vi.stubGlobal("fetch", vi.fn(async (url: string) => (url === "/healthz"
      ? new Response(JSON.stringify({ ok: true, version: "1.1.0", standing: "updating" })) : new Response("", { status: 503 }))));
    const live = await import("./live");
    const stop = live.startLive();
    await vi.advanceTimersByTimeAsync(0);
    Source.last.onerror?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(live.connStore.get()).toMatchObject({ state: "lost", gone: false });
    expect(live.healthStore.get().standing).toBe("updating");
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("refused"); }));
    Source.last.onerror?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(live.connStore.get().gone).toBe(true);
    Source.last.onopen?.();
    expect(live.connStore.get().gone).toBeUndefined();
    Source.last.send("queue", queue);
    Source.last.onerror?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(live.connStore.get().gone).toBeUndefined();  // it has its data, and shows that
    stop();
  });

  it("from away, says why before the held stream ends, and goes live on it", async () => {
    document.documentElement.dataset.away = JSON.stringify({ node: "build-1", device: "alice-pc" });
    vi.stubGlobal("fetch", vi.fn(async (url: string) => (url.startsWith("/healthz")
      ? new Response(JSON.stringify({ ok: true, problem: "no", problem_code: "remote.away_off" })) : new Response("", { status: 503 }))));
    const live = await import("./live");
    const stop = live.startLive();
    await vi.advanceTimersByTimeAsync(2000);
    expect(live.connStore.get()).toMatchObject({ state: "lost", gone: false });
    expect(live.healthStore.get().problem_code).toBe("remote.away_off");
    Source.last.onopen?.();
    expect(live.connStore.get().state).toBe("live");
    stop();
    delete document.documentElement.dataset.away;
  });

  it("reloads on a new version, carrying the queue for the new page", async () => {
    const { stop } = await opened();
    Source.last.onerror?.();
    served.version = "1.2.0";
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).toHaveBeenCalledTimes(1);
    const reload = vi.fn();
    vi.stubGlobal("location", { reload });
    reloads.mock.calls[0][0]();
    expect(reload).toHaveBeenCalled();
    expect(JSON.parse(sessionStorage.getItem("mulebox-carried-view") ?? "{}").snapshot).toEqual(queue);
    stop();
  });

  it("reloads on a new build under the same version, only after a loss", async () => {
    const { stop } = await opened();
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';
    Source.last.onopen?.();  // an open with nothing lost before it reads no page
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).not.toHaveBeenCalled();
    Source.last.onerror?.();
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).toHaveBeenCalledTimes(1);
    stop();
  });

  it("starts a reloaded page on the carried queue, never empty, until a fresh one comes", async () => {
    sessionStorage.setItem("mulebox-carried-view", JSON.stringify(
      { snapshot: queue, age_ms: 2000, heard: Date.now() - 5000, scroll: 0, saved: Date.now() - 1000 }));
    const live = await import("./live");
    const stop = live.startLive();
    expect(live.queueStore.get().snapshot).toEqual(queue);
    expect(live.connStore.get()).toMatchObject({ state: "connecting", heard: Date.now() - 5000 });
    expect(performance.now() - live.queueStore.get().at).toBeGreaterThanOrEqual(3000);  // its times go on from then
    const fresh = { ...queue, now: 1010 };
    Source.last.onopen?.();
    Source.last.send("queue", fresh);
    expect(live.queueStore.get().snapshot).toEqual(fresh);
    expect(live.connStore.get().state).toBe("live");
    stop();
  });

  it("never reloads twice in a row: a page started on a carried view checks no build", async () => {
    sessionStorage.setItem("mulebox-carried-view", JSON.stringify(
      { snapshot: queue, age_ms: 0, heard: Date.now(), scroll: 0, saved: Date.now() }));
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';
    const live = await import("./live");
    const stop = live.startLive();
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).not.toHaveBeenCalled();
    stop();
  });

  it("checks the build again on later reopenings, after the one it skipped", async () => {
    sessionStorage.setItem("mulebox-carried-view", JSON.stringify(
      { snapshot: queue, age_ms: 0, heard: Date.now(), scroll: 0, saved: Date.now() }));
    const live = await import("./live");
    const stop = live.startLive();
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';  // rebuilt under 1.1.0
    Source.last.onerror?.();
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).toHaveBeenCalledTimes(1);
    stop();
  });

  it("tries the build check again when `/healthz` fails on the reopening", async () => {
    const { stop } = await opened();
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';
    served.health = 503;
    Source.last.onerror?.();
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).not.toHaveBeenCalled();
    served.health = 200;
    await vi.advanceTimersByTimeAsync(5000);
    expect(reloads).toHaveBeenCalledTimes(1);
    stop();
  });

  it("asks for the queue over HTTP at once when nothing was carried", async () => {
    const live = await import("./live");
    const stop = live.startLive();  // the stream has not opened yet
    await vi.advanceTimersByTimeAsync(0);
    expect(live.queueStore.get().snapshot).toEqual(queue);
    stop();
  });

  it("stamps a health answer with when it was asked", async () => {
    const live = await import("./live");
    let release: () => void = () => undefined;
    vi.stubGlobal("fetch", vi.fn((url: string) => (url === "/healthz"
      ? new Promise<Response>((done) => { release = () => done(answer(url)); }) : Promise.resolve(answer(url)))));
    const stop = live.startLive();
    const asked = Date.now() / 1000;
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(4000);
    release();
    await vi.advanceTimersByTimeAsync(0);
    expect(live.healthStore.get().at).toBe(asked);
    stop();
  });

  it("goes live even where the browser refuses session storage", async () => {
    vi.stubGlobal("sessionStorage", undefined);
    Object.defineProperty(window, "sessionStorage", { configurable: true, get: () => { throw new Error("denied"); } });
    try {
      const live = await import("./live");
      const stop = live.startLive();
      Source.last.onopen?.();
      expect(live.connStore.get().state).toBe("live");
      stop();
    } finally {
      Object.defineProperty(window, "sessionStorage", { configurable: true, value: storage });
    }
  });

  // Answers held back until released, in the order asked, to replay a slow network.
  function holding(urls: string[]) {
    const held: { url: string; release: (page?: string) => void }[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string) => (urls.includes(url)
      ? new Promise<Response>((done) => { held.push({ url, release: () => done(answer(url)) }); })
      : Promise.resolve(answer(url)))));
    return held;
  }

  it("keeps a reconnect's build check when an older check's `/` answers late", async () => {
    const { live, stop } = await opened();
    const held = holding(["/"]);
    Source.last.onerror?.();
    Source.last.onopen?.();  // first reopening: still build A, its `/` slow
    await vi.advanceTimersByTimeAsync(0);
    const first = held.shift()!;
    let releaseHealth: () => void = () => undefined;
    vi.stubGlobal("fetch", vi.fn((url: string) => (url === "/healthz"
      ? new Promise<Response>((done) => { releaseHealth = () => done(answer(url)); }) : Promise.resolve(answer(url)))));
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';
    Source.last.onerror?.();
    Source.last.onopen?.();  // second reopening, now build B, its `/healthz` slow
    await vi.advanceTimersByTimeAsync(0);
    served.page = '<script type="module" src="/app/assets/index-A.js"></script>';
    first.release();  // build A's page, from before the second reconnect
    await vi.advanceTimersByTimeAsync(0);
    served.page = '<script type="module" src="/app/assets/index-B.js"></script>';
    releaseHealth();
    await vi.advanceTimersByTimeAsync(0);
    expect(reloads).toHaveBeenCalledTimes(1);
    expect(live.connStore.get().state).toBe("live");
    stop();
  });

  it("never lets a late health answer replace a later one", async () => {
    const live = await import("./live");
    const held = holding(["/healthz"]);
    const stop = live.startLive();
    Source.last.onopen?.();  // asked first, from before the upgrade ended
    await vi.advanceTimersByTimeAsync(1000);
    const early = held.shift()!;
    void live.checkHealth();  // asked later
    await vi.advanceTimersByTimeAsync(0);
    const later = held.shift()!;
    later.release();
    await vi.advanceTimersByTimeAsync(0);
    const kept = live.healthStore.get();
    early.release();
    await vi.advanceTimersByTimeAsync(0);
    expect(live.healthStore.get()).toBe(kept);
    expect(live.healthStore.get().at).toBe(Date.now() / 1000);  // the later question's
    stop();
  });

  it("never moves the queue back to an older stream snapshot after a newer one over HTTP", async () => {
    const live = await import("./live");
    const stop = live.startLive();
    await vi.advanceTimersByTimeAsync(0);  // the HTTP queue, at 1000
    expect(live.queueStore.get().snapshot?.now).toBe(1000);
    Source.last.onopen?.();
    Source.last.send("queue", { ...queue, now: 990, running: [] });  // the stream's first, delayed
    expect(live.queueStore.get().snapshot?.now).toBe(1000);
    Source.last.send("queue", { ...queue, now: 1005, running: [] });
    expect(live.queueStore.get().snapshot?.now).toBe(1005);
    Source.last.send("queue", { ...queue, now: 1001 });  // past the HTTP one, the stream is in order
    expect(live.queueStore.get().snapshot?.now).toBe(1001);
    stop();
  });

  it("carries the upgrade it follows across its reload, so its ending is still said", async () => {
    const { stop } = await opened();
    const followed = await import("./followed");
    const ended: Job = { job_id: "u-0", kind: "upgrade", state: "finished", branch: "1.2.0" };
    followed.follow([ended]);
    Source.last.onerror?.();
    served.version = "1.2.0";
    Source.last.onopen?.();
    await vi.advanceTimersByTimeAsync(0);
    vi.stubGlobal("location", { reload: vi.fn() });
    reloads.mock.calls[0][0]();
    stop();
    vi.resetModules();
    const reopened = await import("./live");
    const stopAgain = reopened.startLive();
    expect((await import("./followed")).followedJobs()).toEqual([ended]);
    stopAgain();
  });
});
