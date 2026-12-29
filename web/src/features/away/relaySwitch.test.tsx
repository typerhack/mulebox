// The relay's switch on a dev machine's own page (M36.2): it works with the node silent, names only what is
// known, and sends a code at home alone.

import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { connStore, queueStore } from "../../state/live";
import { relayStore, type RelayBody } from "../../state/relaySwitch";
import { remoteAwayStore } from "../../state/remoteAway";
import type { Job, QueueSnapshot } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { AwayRemotePage } from "./AwayRemotePage";

const NOW = Date.now() / 1000;
const body = (state: "on" | "off" | "unknown", more: Partial<RelayBody> = {}): RelayBody => ({ node: "build-1", vps: true, home: false, relay: { state, until: null, nodes: false }, lock: null, ...more });
let relay: RelayBody, sent: unknown[], asked: string[], refuse: object | null;
beforeEach(() => {
  refuse = null;
  sent = []; asked = [];
  relayStore.set({ body: null, problem: null });
  remoteAwayStore.set({ body: null, problem: null, ended: null });
  queueStore.set({ snapshot: null, at: 0 });
  connStore.set({ state: "lost", text: "" });
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const reply = (said: unknown, status = 200) => new Response(JSON.stringify(said), { status });
    if (init?.method === "POST") { sent.push(JSON.parse(String(init.body))); if (refuse) { const said = refuse; refuse = null; return reply(said, 409); } relay = body("on"); return reply({ on: true }); }
    asked.push(url);
    return url === "/api/relay" ? reply(relay) : reply("no answer", 502);
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); connStore.set({ state: "connecting", text: "" }); });
const open = (first: RelayBody) => { relay = first; return act(async () => { render(<TipProvider><AwayRemotePage at={{ node: "build-1", device: "alice-laptop" }} /></TipProvider>); }); };
const press = (name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });

describe("the relay's switch", () => {
  it("starts a stopped relay for 8 hours with no code, and then waits for the node", async () => {
    await open(body("off"));
    expect(screen.getByText("The relay is off. build-1 cannot be reached from here.")).toBeTruthy();
    expect(screen.queryByLabelText(/^Code from/)).toBeNull();
    await press("Start the relay");
    expect(sent).toEqual([{ act: "on", seconds: 28800 }]);
    expect(screen.getByText(/Waiting for build-1, about a minute/)).toBeTruthy();
    expect(screen.queryByText(/has not connected/)).toBeNull();
  });

  it("offers no time where nodes in other places keep the relay on, also when the start is what tells it", async () => {
    await open(body("off"));
    refuse = { error: "remote.relay_held", message: "nodes in other places keep the relay on, so no time stops it" };
    await press("Start the relay");
    expect(screen.getAllByRole("alert").map((one) => one.textContent)).toContain("Nodes in other places keep the relay on, so no time stops it. You can start it until you turn it off.");
    expect(screen.queryByText("8 hours")).toBeNull();
    expect(screen.queryByText(/Turns off by itself/)).toBeNull();
    await press("Start the relay");
    expect(sent).toEqual([{ act: "on", seconds: 28800 }, { act: "on", always: true }]);
    cleanup();
    await open(body("on", { relay: { state: "on", until: null, nodes: true } }));
    await press("Change how long");
    expect(screen.queryByText("8 hours")).toBeNull();
    expect(screen.getByText("Until I turn it off")).toBeTruthy();
  });

  it("names both reasons where the VPS says nothing, and how to name it", async () => {
    await open(body("unknown", { vps: false }));
    expect(screen.getByText(/Either the relay is off, or build-1 is not connected to it/)).toBeTruthy();
    expect(screen.getByText("mulebox away status --vps <its ssh name>")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Start the relay" })).toBeNull();
  });

  it("says what stopping cuts off before it does, and leaves the lock unless it is ticked", async () => {
    connStore.set({ state: "live", text: "" });
    const job = { job_id: "j1", project: "example-app", job: "check", transfer: { kind: "upload", device: "alice-laptop", state: "moving" } } as unknown as Job;
    queueStore.set({ snapshot: { queued: [job, { ...job, job_id: "j2", project: "other", transfer: { ...job.transfer, device: "alice-mini" } }], running: [], recent: [] } as unknown as QueueSnapshot, at: 0 });
    await open(body("on"));
    await press("Stop the relay");
    expect(sent).toEqual([]);
    expect(screen.getByText(/This page loses build-1 at once/)).toBeTruthy();
    expect(screen.getByText("From this machine this breaks off the upload of example-app / check.")).toBeTruthy();
    await press("Stop it now");
    await press("Stop the relay");
    await act(async () => { fireEvent.click(screen.getByRole("checkbox")); });
    await press("Stop it now");
    expect(sent).toEqual([{ act: "off" }, { act: "off", lock: true }]);
  });

  it("asks the code at home, where the lock opens with it, and not where it is open already", async () => {
    const lock = { on: false, always: false, connected: false, can_always: true };
    await open(body("off", { home: true, lock }));
    expect((screen.getByRole("button", { name: "Start the relay" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/^Code from/), { target: { value: "123456" } });
    await press("Start the relay");
    expect(sent).toEqual([{ act: "on", seconds: 28800, code: "123456" }]);
    cleanup();
    await open(body("off", { home: true, lock: { ...lock, on: true, always: true } }));
    expect(screen.queryByLabelText(/^Code from/)).toBeNull();
  });

  it("asks once a minute while the node is silent, and never while it answers", async () => {
    vi.useFakeTimers({ now: NOW * 1000 });
    await open(body("on"));
    const asks = () => asked.filter((url) => url === "/api/relay").length;
    expect(asks()).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(121_000); });
    expect(asks()).toBe(3);
    await act(async () => { connStore.set({ state: "live", text: "" }); await vi.advanceTimersByTimeAsync(121_000); });
    expect(asks()).toBe(3);
  });

  it("has a row for each of several, and names the one it starts or stops", async () => {
    const on = { state: "on", until: null, nodes: false } as const, off = { state: "off", until: null, nodes: null } as const;
    const relays = [{ id: "first", name: "main", vps: true, use: "own" as const, relay: on, lock: null }, { id: "3f1c9a5b7d2e4860", name: "studio", vps: true, use: "backup" as const, relay: off, lock: null },
                    { id: "b82d0c6e19f4a735", name: "spare", vps: false, use: null, relay: { state: "unknown" as const, until: null, nodes: null }, lock: null }];
    await open(body("on", { relays }));
    const row = (name: string) => within(screen.getByRole("group", { name }));
    expect(row("spare").getByText("mulebox away status --relay spare --vps <its ssh name>")).toBeTruthy();
    await act(async () => { fireEvent.click(row("main").getByRole("button", { name: "Stop" })); });
    expect(screen.getByText(/This machine has no other relay that runs, so it loses build-1/)).toBeTruthy();
    await press("Stop it now");
    expect(sent).toEqual([{ act: "off", relay: "first" }]);
    cleanup();
    await open(body("on", { relays }));
    await act(async () => { fireEvent.click(row("studio").getByRole("button", { name: "Start" })); });
    await press("Start the relay");
    expect(sent.at(-1)).toEqual({ act: "on", relay: "3f1c9a5b7d2e4860", seconds: 28800 });
  });

  it("shows the address of the one a code opens, and sends it with the code", async () => {
    const off = { state: "off", until: null, nodes: null } as const, lock = { on: false, always: false, connected: false, can_always: true };
    const relays = [{ id: "first", name: "main", vps: true, use: "own" as const, relay: off, lock, host: "m.example.com", url: "wss://m.example.com" },
                    { id: "3f1c9a5b7d2e4860", name: "studio", vps: true, use: "backup" as const, relay: off, lock, host: "relay.example.net", url: "wss://relay.example.net" }];
    await open(body("off", { home: true, lock, relays }));
    await act(async () => { fireEvent.click(within(screen.getByRole("group", { name: "studio" })).getByRole("button", { name: "Start" })); });
    expect(screen.getByText(/^This code opens the relay/).textContent).toBe("This code opens the relay studio at relay.example.net.");
    fireEvent.change(screen.getByLabelText(/^Code from/), { target: { value: "123456" } });
    await press("Start the relay");
    expect(sent.at(-1)).toEqual({ act: "on", relay: "3f1c9a5b7d2e4860", seconds: 28800, code: "123456", url: "wss://relay.example.net" });
  });
});
