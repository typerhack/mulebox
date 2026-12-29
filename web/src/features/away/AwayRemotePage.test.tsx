// The Remote access page opened away from home (M36): only what the gateway's `may` names is drawn.

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AwayChange, AwayRemote } from "../../lib/remoteAway";
import { remoteAwayStore } from "../../state/remoteAway";
import { TipProvider } from "../../ui/Tip";
import { AwayRemotePage } from "./AwayRemotePage";

const NOW = Date.now() / 1000;
const ALL: AwayChange[] = ["compose_on", "project_add", "revoke", "compose_off", "project_off", "revoke_self", "lock"];
const body = (more: Partial<AwayRemote> = {}) => ({
  now: NOW, device: { name: "alice-laptop", short: "7f3a91c2", fingerprint: "SHA256:7f3a91c2", state: "trusted", projects: ["example-app"], compose: [], last_used: NOW, trust_ends: NOW + 9e6 },
  away: { on: true, until: NOW + 3600 }, relays: [{ url: "wss://m.example.com", connected_since: NOW - 60 }], limits: { sessions: 8 }, sessions: [{ since: NOW }], uploads: 0, watches: 0,
  codes_locked_until: null, others: [{ name: "alice-mini", last_used: NOW - 9000 }], may: ALL, audit: [], ...more }) as AwayRemote;
let answer: { status: number; body: unknown }, sent: unknown[];
const reply = (status: number, said: unknown) => new Response(JSON.stringify(said), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  sent = [];
  answer = { status: 200, body: { change: "x", changed: true, ends: false } };
  remoteAwayStore.set({ body: null, problem: null, ended: null });
  document.documentElement.dataset.away = JSON.stringify({ node: "build-1", device: "alice-laptop" });
});
afterEach(() => { cleanup(); delete document.documentElement.dataset.away; vi.unstubAllGlobals(); });

async function open(read: AwayRemote | { status: number; body: unknown }) {
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (url.startsWith("/api/relay")) return reply(200, { node: "build-1", vps: true, home: false, relay: { state: "on", until: null, nodes: false }, lock: null });
    if (init?.method === "POST") { sent.push(JSON.parse(String(init.body))); return reply(answer.status, answer.body); }
    return "status" in read ? reply(read.status, read.body) : reply(200, read);
  });
  await act(async () => { render(<TipProvider><AwayRemotePage at={{ node: "build-1", device: "alice-laptop" }} /></TipProvider>); });
}
const press = (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });
const typeCode = (code: string) => fireEvent.change(screen.getByRole("textbox", { name: /code/i }), { target: { value: code } });

describe("remote access from away", () => {
  it("draws no control that is not open, and says what is only at home", async () => {
    await open(body({ may: [] }));
    expect(screen.queryAllByRole("switch")).toEqual([]);
    for (const name of ["Shut the lock", "Revoke this machine", "Add a project"]) expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.getByText(/^Only at home: pairing/)).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /alice-mini/ })); });
    expect(screen.queryByRole("button", { name: "Revoke" })).toBeNull();
  });

  it("allows compose for one project with one code, sent as the gateway takes it", async () => {
    await open(body());
    await act(async () => { fireEvent.click(screen.getByRole("switch", { name: /^example-app:\s*Compose from away$/ })); });
    typeCode("123456"); await press("Allow");
    expect(sent).toEqual([{ change: "compose_on", project: "example-app", code: "123456" }]);
  });

  it("asks before it shuts the lock, sends no code, and then says that it is cut off", async () => {
    answer.body = { change: "lock", changed: true, ends: true };
    await open(body());
    await press("Shut the lock");
    expect(sent).toEqual([]);
    expect(screen.getByText(/this one too\. Only home opens it again/)).toBeTruthy();
    await press("Shut it now");
    expect(sent).toEqual([{ change: "lock" }]);
    expect(screen.getByText("The lock is shut")).toBeTruthy();
  });

  it("revokes another dev machine with a code, and says a refusal in the gateway's words", async () => {
    answer = { status: 409, body: { error: "remote.code_wrong", message: "that code is wrong" } };
    await open(body());
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: /alice-mini/ })); });
    await press("Revoke"); typeCode("111111"); await press("Revoke now");
    expect(sent).toEqual([{ change: "revoke", device: "alice-mini", code: "111111" }]);
    expect(screen.getByRole("alert").textContent).toContain("that code is wrong");
  });

  it("says a lock-out, and an older gateway, plainly", async () => {
    await open(body({ codes_locked_until: NOW + 900 }));
    expect(screen.getByRole("status").textContent).toContain("so do codes at home");
    cleanup();
    remoteAwayStore.set({ body: null, problem: null, ended: null });
    await open({ status: 409, body: { error: "remote.gateway_old", message: "the gateway on the node is too old" } });
    expect(screen.getByText("the gateway on the node is too old")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });
});
