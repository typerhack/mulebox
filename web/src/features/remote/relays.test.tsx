// Several relays on the node's page (M36.4): one row each, each act named by its id, who uses which, and no home
// token on a page that came over plain HTTP.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { bodyOf, picked, relaysOf, unheard, wholeOf, type Relay } from "../../lib/relays";
import type { Device, RemoteBody } from "../../lib/remote";
import { TipProvider } from "../../ui/Tip";
import { RelayPanel } from "./RelayPanel";

const NOW = 1_800_000_000, STUDIO = "3f1c9a5b7d2e4860";
const service = { running: true, at: NOW, connected: true, connected_since: NOW - 60, sessions: [] };
const laptop = { name: "alice-laptop", state: "trusted", relays: ["first"], relays_heard: ["first"], projects: [] } as unknown as Device;
const main: Relay = { id: "first", name: "main", named: true, host: "m.example.com", away: { on: true, until: NOW + 7200 }, users: [{ name: "alice-laptop", role: "device" }], service };
const studio: Relay = { id: STUDIO, name: "studio", named: true, host: "relay.example.net", url: "wss://relay.example.net", away: { on: false }, users: [], service: { ...service, connected: false } };
const body = (more: Partial<RemoteBody> = {}): RemoteBody => ({ installed: true, sealed: true, features: ["always-v1", "relays-v1"], relay: "wss://m.example.com", route: null, devices: [laptop], nodes: [],
  far: null, away: main.away, service, relays: [main, studio], ...more });
let sent: [string, unknown][], refuse: Record<string, object>;
beforeEach(() => {
  sent = []; refuse = {}; localStorage.clear();
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const json = (status: number, said: unknown) => new Response(JSON.stringify(said), { status, headers: { "Content-Type": "application/json" } });
    if (init?.method !== "POST") return json(200, body());
    sent.push([url.split("/").pop()!, JSON.parse(String(init.body))]);
    return refuse[url] ? json(409, refuse[url]) : json(200, { ok: true });
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const open = (more: Partial<RemoteBody> = {}) => render(<TipProvider><RelayPanel body={body(more)} node="build-1" now={NOW} can /></TipProvider>);
const press = (role: string, name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole(role, { name })); });
const type = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const menu = (name: string) => act(async () => { fireEvent.keyDown(screen.getByRole("button", { name: `More for ${name}` }), { key: "Enter" }); });

describe("several relays", () => {
  it("has a switch each, and each act names its relay", async () => {
    open();
    expect(screen.getByRole("switch", { name: "main" }).getAttribute("aria-checked")).toBe("true");
    await press("switch", "main");
    expect(sent).toEqual([["away-off", { relay: "first" }]]);
    await press("switch", "studio");
    // The address beside the name, and with the code: a name is changed with none.
    expect(screen.getByText(/^This code opens the relay/).textContent).toBe("This code opens the relay studio at relay.example.net.");
    type(/^Code from/, "123456");
    await press("button", "Turn on");
    expect(sent.slice(1)).toEqual([["probe", { relay: STUDIO }], ["on", { relay: STUDIO, url: "wss://relay.example.net", seconds: 10800, code: "123456" }]]);
  });

  it("asks before it removes one, saying who is left without it, and renames it by its id", async () => {
    open();
    await menu("main");
    await press("menuitem", /^Remove this relay/);
    expect(screen.getByText(/One machine uses it and must be given another/)).toBeTruthy();
    expect(sent).toEqual([]);
    await press("menuitem", "Remove it");
    expect(sent).toEqual([["relay-remove", { relay: "first" }]]);
    cleanup(); open();
    await menu("studio");
    await press("menuitem", /^Rename/);
    type(/^A name of your own/, "");
    await press("button", "Rename");
    expect(sent.at(-1)).toEqual(["relay-name", { relay: STUDIO, name: null }]);
  });

  it("adds another beside them with a name, then asks who uses it", async () => {
    open();
    await press("button", "Add a relay");
    type(/^Its address/, "new.example.com"); type(/^Home token/, "mbh1_secret"); type(/^A name of your own/, "travel"); type(/^Code from/, "123456");
    await press("button", "Add and turn on");
    expect(sent).toEqual([["relay", { add: true, name: "travel", url: "new.example.com", token: "mbh1_secret", always: true, code: "123456" }]]);
    expect(screen.getByRole("region", { name: "Who uses which" })).toBeTruthy();
  });

  it("gives a machine a backup, and asks the code only where the gateway wants it", async () => {
    refuse["/api/remote/device-relays"] = { error: "remote.code_needed", message: "needs a code" };
    open();
    await menu("studio");
    await press("menuitem", /^Who uses it/);
    const row = within(screen.getByRole("group", { name: "The relays of alice-laptop" }));
    await act(async () => { fireEvent.change(row.getByLabelText("Backup"), { target: { value: STUDIO } }); });
    expect(sent).toEqual([["device-relays", { name: "alice-laptop", set: ["first", STUDIO], urls: { [STUDIO]: "wss://relay.example.net" } }]]);
    expect(screen.getByText(/^studio is at/).textContent).toMatch(/^studio is at relay\.example\.net and on, so/);
    refuse = {};
    type(/^Six digit code/, "123456");
    await press("button", "Give it");
    expect(sent.at(-1)).toEqual(["device-relays", { name: "alice-laptop", set: ["first", STUDIO], urls: { [STUDIO]: "wss://relay.example.net" }, code: "123456" }]);
  });

  it("says that one it cannot read is shut, and lets it only be removed", async () => {
    open({ relays: [main, { ...studio, broken: "always.json: expected value" }] });
    expect(screen.getByText(/^Nobody comes in through this relay/).parentElement!.textContent).toMatch(/always\.json: expected value.*The other relays go on/);
    expect((screen.getByRole("switch", { name: "studio" }) as HTMLButtonElement).disabled).toBe(true);
    await menu("studio");
    expect(screen.getAllByRole("menuitem").map((one) => one.textContent)).toEqual([expect.stringMatching(/^Remove this relay/)]);
  });

  it("does not say to remove one whose lock cannot be written, as that would not work either", async () => {
    open({ relays: [main, { ...studio, broken: "its lock could not be set to what was last said of it: No space left on device" }] });
    const said = screen.getByText(/^Nobody comes in through this relay/).parentElement!.textContent;
    expect(said).toMatch(/On build-1 its lock could not be set.*No space left on device.*tries again every few seconds/);
    expect(said).not.toMatch(/add it again|cannot read/);
    expect(screen.getByText("The node cannot write its lock.")).toBeTruthy();
  });
});

describe("a page over plain HTTP", () => {
  it("has no field for a home token, and names the two ways to give it", async () => {
    open({ sealed: false });
    await press("button", "Add a relay");
    expect(screen.queryByLabelText(/Home token/)).toBeNull();
    expect(screen.getByText(/anybody on your network could read the home token/)).toBeTruthy();
    expect(screen.getByText("mulebox dashboard open")).toBeTruthy();
    expect(screen.getByText(/mulebox-gateway relay add --name <name> --url wss:\/\/<address>$/)).toBeTruthy();
  });
});

describe("a failure that left the lock as it stands", () => {
  it.each([
    [{ put_back: false, away: true, always: true }, /^The lock was not put back as it was: it is open until you turn it off\./],
    [{ put_back: false, away: false }, /^The lock was left shut\./],
    [{ put_back: true, away: true }, /^Nothing was turned on\./],
  ])("%j", async (stands, words) => {
    refuse["/api/remote/on"] = { error: "remote.relay_off", message: "no line in 20 s", ...stands };
    open();
    await press("switch", "studio");
    type(/^Code from/, "123456");
    await press("button", "Turn on");
    expect(screen.getByRole("alert").textContent).toMatch(words);
  });
});

describe("the relays of a body", () => {
  it("reads the one of an older gateway from the body itself, with no id to send", () => {
    const old = body({ relays: undefined, features: ["always-v1"] }), [row, ...rest] = relaysOf(old);
    expect([row.id, row.name, rest.length, row.users]).toEqual([null, "m.example.com", 0, [{ name: "alice-laptop", role: "device" }]]);
    expect(bodyOf(old, row)).toBe(old);
    expect(wholeOf(old)).toBe(old);
  });
  it("draws them as one: connected while any that is on is, until the last one ends", () => {
    const lost = { ...studio, away: { on: true, always: true }, service: { ...service, connected: false, last_error: "x" } };
    const whole = wholeOf(body({ relays: [main, lost] }));
    expect([whole.away, whole.service?.connected, whole.service?.last_error]).toEqual([{ on: true, always: true, until: null }, true, null]);
    expect(wholeOf(body({ relays: [{ ...main, away: { on: false } }, studio] })).away?.on).toBe(false);
  });
  it("never has a relay as both, and turns the two round when the backup is picked", () => {
    expect(picked(["a", "b"], "own", "b")).toEqual(["b", "a"]);
    expect(picked(["a", "b"], "own", "c")).toEqual(["c", "b"]);
    expect(picked(["a", "b"], "backup", "")).toEqual(["a"]);
    expect(picked(["a"], "backup", "a")).toEqual(["a"]);
    expect(picked([], "own", "a")).toEqual(["a"]);
  });
  it("says a relay was not heard of only where the gateway knows it", () => {
    expect(unheard({ ...laptop, relays: ["first", STUDIO] }, [main, studio]).map((one) => one.name)).toEqual(["studio"]);
    expect(unheard({ ...laptop, relays: ["first", STUDIO], relays_heard: undefined }, [main, studio])).toEqual([]);
  });
});
