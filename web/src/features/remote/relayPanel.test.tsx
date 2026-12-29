// Remote access turned on from the node's dashboard (M36.2): what is asked, in which order, and what a
// refusal leaves.

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { lengthOf, ownSeconds } from "../../lib/howLong";
import { rowSays, stopsSooner } from "../../lib/relayRow";
import type { RemoteBody } from "../../lib/remote";
import { routeWords } from "../../lib/route";
import { TipProvider } from "../../ui/Tip";
import { RelayPanel } from "./RelayPanel";
import { trustNotices } from "./trustNotices";

const NOW = 1_800_000_000;
const service = { running: true, at: NOW, connected: true, connected_since: NOW - 60, sessions: [] };
const body = (more: Partial<RemoteBody> = {}): RemoteBody => ({ installed: true, features: ["always-v1"], sealed: true, relay: "wss://m.example.com", route: null, devices: [], nodes: [], far: null,
  away: { on: false }, service: { ...service, connected: false }, ...more });
let sent: [string, unknown][], refuse: Record<string, { error: string; message: string }>;
const json = (status: number, said: unknown) => new Response(JSON.stringify(said), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  sent = []; refuse = {}; localStorage.clear();
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (init?.method !== "POST") return json(200, body());
    sent.push([url.split("/").pop()!, JSON.parse(String(init.body))]);
    const refused = refuse[url];
    return refused ? json(409, refused) : json(200, { ok: true });
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const open = (more: Partial<RemoteBody> = {}, can = true) => render(<TipProvider><RelayPanel body={body(more)} node="build-1" now={NOW} can={can} /></TipProvider>);
const press = (role: string, name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole(role, { name })); });
const type = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("the relay's switch on the node", () => {
  it("asks the relay before the code is spent, and with it off sends no code", async () => {
    refuse["/api/remote/probe"] = { error: "remote.relay_off", message: "the relay is off" };
    open();
    await press("switch", "m.example.com");
    type(/^Code from/, "123456");
    await press("button", "Turn on");
    expect(sent).toEqual([["probe", {}]]);
    expect(screen.getByRole("alert").textContent).toMatch(/Nothing was turned on and no code was used\. build-1 cannot start it/);
    await press("button", "Turn on anyway");
    expect(sent.at(-1)).toEqual(["on", { seconds: 10800, code: "123456", anyway: true }]);
  });

  it("keeps it on until it is turned off, and says what that means first", async () => {
    open();
    await press("switch", "m.example.com");
    await press("radio", "Until I turn it off");
    expect(screen.getByText(/stopped only from a dev machine or over ssh to its VPS/)).toBeTruthy();
    type(/^Code from/, "123456");
    await press("button", "Turn on");
    expect(sent.map(([to]) => to)).toEqual(["probe", "on"]);
    expect(sent[1][1]).toEqual({ always: true, code: "123456" });
  });

  it("clears a wrong code and keeps the form", async () => {
    refuse["/api/remote/on"] = { error: "remote.code_wrong", message: "that code is wrong" };
    open();
    await press("switch", "m.example.com");
    type(/^Code from/, "000000");
    await press("button", "Turn on");
    expect(screen.getByRole("alert").textContent).toBe("that code is wrong. Nothing was turned on.");
    expect((screen.getByLabelText(/^Code from/) as HTMLInputElement).value).toBe("");
  });

  it("turns off at once with no code, and offers nothing without the controls", async () => {
    open({ away: { on: true, always: true }, service });
    await press("switch", "m.example.com");
    expect(sent).toEqual([["away-off", {}]]);
    cleanup();
    open({}, false);
    expect(screen.queryByRole("switch")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("takes a first relay with its token hidden, and never shows it again", async () => {
    refuse["/api/remote/relay"] = { error: "remote.relay_off", message: "m2.example.com refused this token" };
    open({ relay: null });
    await press("button", "Add a relay");
    const token = screen.getByLabelText("Home token") as HTMLInputElement;
    expect(token.type).toBe("password");
    type(/^Its address/, "m2.example.com"); type(/^Home token/, "mbh1_secret"); type(/^Code from/, "123456");
    await press("button", "Add and turn on");
    expect(sent).toEqual([["relay", { url: "m2.example.com", token: "mbh1_secret", always: true, code: "123456" }]]);
    expect(document.body.textContent).not.toContain("mbh1_secret");
    expect(screen.getByRole("alert").textContent).toMatch(/^The relay was not added and nothing was turned on\. m2\.example\.com refused this token/);
  });

  it("offers always connected once", async () => {
    open();
    await press("button", "No, thanks");
    expect(screen.queryByText(/Keep it always connected/)).toBeNull();
    cleanup(); open();
    expect(screen.queryByText(/Keep it always connected/)).toBeNull();
  });
});

describe("its words", () => {
  it.each([["90m", 5400], ["2d", 172800], [" 8 H ", 28800], ["4m", null], ["8d", null], ["", null], ["1e3m", null], ["-3h", null]])("%s", (said, seconds) => {
    expect(ownSeconds(said)).toBe(seconds);
  });
  it("sends always or a time, never both", () => {
    expect(lengthOf("always", "2d")).toEqual({ always: true });
    expect(lengthOf("own", "x")).toBeNull();
  });
  it("says each state, and never a connection the gateway did not report", () => {
    const looks = (more: Partial<RemoteBody>) => rowSays(body(more), NOW).look;
    expect(looks({})).toBe("off");
    expect(looks({ away: { on: true, always: true }, service })).toBe("always");
    expect(looks({ away: { on: true, until: NOW + 60 }, service })).toBe("timed");
    expect(looks({ away: { on: true, always: true }, service: { ...service, connected: false, last_error: "x" } })).toBe("lost");
    expect(looks({ away: { on: true, always: true }, service: { ...service, at: NOW - 500 } })).toBe("unknown");
  });
  it("says that the relay stops first, and nothing when it stops later or did not say", () => {
    const stops = (relay_until: number | null, away: RemoteBody["away"]) => stopsSooner(body({ away, service: { ...service, relay_until } }), NOW);
    expect(stops(NOW + 600, { on: true, until: NOW + 7200 })).toMatch(/^The relay stops at .*, before your /);
    expect(stops(NOW + 600, { on: true, always: true })).toMatch(/though the node stays always connected/);
    expect([stops(NOW + 7200, { on: true, until: NOW + 600 }), stops(null, { on: true, always: true }), stops(NOW + 600, { on: false })]).toEqual([null, null, null]);
  });
  it("has the header say always connected, and a pairing that ends soon a notice", () => {
    expect(routeWords({ state: "away", always: true, until: null }).long).toBe("Always connected");
    const soon = trustNotices({ state: "off", trust_soon: [{ name: "alice-laptop", ends: NOW + 86400 * 3 }, { name: "gone", ends: NOW - 1 }] }, NOW);
    expect(soon.map((one) => one.group)).toEqual(["know"]);
  });
});
