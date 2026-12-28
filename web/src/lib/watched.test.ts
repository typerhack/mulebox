import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getJson, post, tokenStore } from "./api";
import { heardHello, heardTold, streamLost, watched } from "./watched";

let gets: string[] = [], shown: { key: string; turn: number; paths: string[]; again: string[] }[] = [], stops: (() => void)[] = [];
let hidden = false, fails = false;

beforeEach(() => {
  vi.useFakeTimers();
  gets = []; shown = []; stops = []; hidden = false; fails = false;
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (url === "/api/session") return new Response(JSON.stringify({ action_token: "t" }));
    if (url === "/api/usage?worker=b") return new Response("no", { status: 502 });
    if (init?.method === "POST" && url !== "/api/watched") return new Response("{}");
    if (init?.method === "POST") {
      shown.push(JSON.parse(String(init.body)));
      return new Response("{}", { status: fails ? 500 : 200 });
    }
    gets.push(url);
    return new Response(JSON.stringify({ asked: gets.length }));
  });
});
afterEach(() => {
  for (const stop of stops) stop();
  streamLost();
  tokenStore.set(undefined);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const settle = (ms = 0) => vi.advanceTimersByTimeAsync(ms);
function view(path: string, busy: () => boolean = () => false) {
  const got: unknown[] = [];
  const stop = watched(() => [path], (opening) => {
    if (opening || !busy()) void getJson(path).then((body) => got.push(body), (failure) => got.push(String(failure)));
  }, 5000);
  stops.push(stop);
  return { got, stop };
}

describe("what a page shows", () => {
  it("is told on the open stream, and nothing is asked", async () => {
    heardHello({ key: "k1" });
    const { got, stop } = view("/api/remote");
    await settle();
    expect(shown).toEqual([{ key: "k1", turn: 1, paths: ["/api/remote"], again: ["/api/remote"] }]);
    heardTold({ path: "/api/remote", body: { a: 1 } });
    await settle(60_000);
    heardTold({ path: "/api/remote", status: 404, text: "none" });
    await settle(60_000);
    expect(got).toEqual([{ a: 1 }, "Error: 404 none"]);
    expect(gets).toEqual([]);
    stop();
    await settle();
    expect(shown.at(-1)).toMatchObject({ turn: 2, paths: [] });
  });

  it("is asked for as before with no such stream, and once the stream is lost", async () => {
    const { got } = view("/api/remote");
    await settle(10_000);
    expect(gets).toHaveLength(3);
    heardHello({ key: "k1" });
    heardTold({ path: "/api/remote", body: { told: true } });
    await settle(20_000);
    expect(gets).toHaveLength(3);
    expect(got.at(-1)).toEqual({ told: true });
    streamLost();
    await settle(5000);
    expect(gets).toHaveLength(4);
    heardHello({ key: "k2" });  // a new stream is told again what the page shows
    await settle();
    expect(shown.at(-1)).toEqual({ key: "k2", turn: 1, paths: ["/api/remote"], again: ["/api/remote"] });
  });

  it("is none while the page is hidden", async () => {
    heardHello({ key: "k1" });
    view("/api/remote");
    await settle();
    hidden = true;
    document.dispatchEvent(new Event("visibilitychange"));
    await settle(60_000);
    expect(shown.at(-1)?.paths).toEqual([]);
    hidden = false;
    document.dispatchEvent(new Event("visibilitychange"));
    await settle();
    expect(shown.at(-1)?.paths).toEqual(["/api/remote"]);
    expect(gets).toEqual([]);
  });

  it("waits for a view that is busy, and is asked for once when nothing is told", async () => {
    let busy = false;
    heardHello({ key: "k1" });
    const { got } = view("/api/remote", () => busy);
    heardTold({ path: "/api/remote", body: 1 });
    busy = true;
    heardTold({ path: "/api/remote", body: 2 });
    await settle(3000);
    expect(got).toEqual([1]);
    busy = false;
    await settle(1000);
    expect(got).toEqual([1, 2]);
    fails = true;
    view("/api/storage");
    await settle(30_000);
    expect(gets).toEqual(["/api/storage"]);
    expect(shown.filter((one) => one.paths.length === 2).length).toBeGreaterThan(1);  // said again
  });

  it("is told again, changed or not, after the page read or changed something itself", async () => {
    heardHello({ key: "k1" });
    view("/api/remote");
    view("/api/asks");
    await settle();
    heardTold({ path: "/api/remote", body: 1 });
    heardTold({ path: "/api/asks", body: 1 });
    await settle(3000);
    expect(shown).toHaveLength(1);
    await getJson("/api/remote");
    await settle();
    expect(shown.at(-1)).toMatchObject({ turn: 2, again: ["/api/remote"] });
    await post("/api/order", {});
    await settle();
    expect(shown.at(-1)).toMatchObject({ turn: 3, again: ["/api/remote", "/api/asks"] });
    await getJson("/api/usage?worker=b").catch(() => null);
    await settle(10_000);
    expect(shown.at(-1)).toMatchObject({ turn: 4, again: ["/api/remote", "/api/asks"] });
  });

  it("asks for a graph whole when it has none to join the new readings to", async () => {
    heardHello({ key: "k1" });
    const path = "/api/metrics?machine=build-2";
    view(path);
    await settle();
    heardTold({ path, more: { history: [{ t: 4 }] }, from: 2 });
    await settle();
    expect(shown.at(-1)).toMatchObject({ turn: 2, again: [path] });
  });

  it("joins a graph's new readings to those it had", async () => {
    heardHello({ key: "k1" });
    const path = "/api/metrics?machine=build-2", at = (...t: number[]) => t.map((one) => ({ t: one }));
    const { got } = view(path);
    heardTold({ path, body: { last_seen: 3, history: at(1, 2, 3) } });
    heardTold({ path, more: { history: at(4) }, from: 2 });
    await settle();
    expect(got.at(-1)).toEqual({ history: at(2, 3, 4) });
  });
});
