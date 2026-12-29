// The decoy on a relay's VPS: the notice when it was used, one a relay, and its hash given for a relay
// added before there was one.

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { DecoyUsed, Relay } from "../../lib/relays";
import type { RemoteBody } from "../../lib/remote";
import { TipProvider } from "../../ui/Tip";
import { decoyNotices, decoyOffNotices } from "./decoyNotices";
import { RelayRow } from "./RelayRow";

const NOW = Date.now() / 1000, HASH = "ab".repeat(32);
const used = (more: Partial<DecoyUsed> = {}): DecoyUsed => ({ relay: "first", name: "travel", count: 3, through: 9, generation: "0f0f0f0f0f0f0f0f", first: NOW - 600, last: NOW - 60, from: "192.0.2.44", ...more });
let sent: [string, unknown][], refuse: object | null;
beforeEach(() => {
  sent = []; refuse = null; tokenStore.set("t");
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const json = (status: number, said: unknown) => new Response(JSON.stringify(said), { status, headers: { "Content-Type": "application/json" } });
    if (init?.method !== "POST") return json(200, { installed: true });
    sent.push([url.split("/").pop()!, JSON.parse(String(init.body))]);
    return refuse ? json(409, refuse) : json(200, { ok: true });
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const press = (role: string, name: string | RegExp) => act(async () => { fireEvent.click(screen.getByRole(role, { name })); });
const type = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("the notice", () => {
  it("is one a relay, waits for an answer, cannot be hidden, and says when, how often and from where", async () => {
    const [one, two] = decoyNotices([used(), used({ relay: "0011223344556677", name: "studio", count: 1, from: null })]);
    expect([one.group, one.level, one.hideable, one.id === two.id]).toEqual(["answer", "danger", undefined, false]);
    render(<>{one.content}</>);
    expect(screen.getByText(/decoy token from travel's VPS/)).toBeTruthy();
    expect(document.body.textContent).toMatch(/ 3 times since (today|yesterday) .*, from 192\.0\.2\.44\. It let nobody in/);
    expect(screen.getByRole("link", { name: "Go to its switch" }).getAttribute("href")).toBe("#/remote");
    await press("button", "Seen");
    expect(sent).toEqual([["decoy-seen", { relay: "first", through: 9, generation: "0f0f0f0f0f0f0f0f" }]]);
    cleanup(); render(<>{two.content}</>);
    expect(document.body.textContent).toMatch(/ Once, .*, from an unknown address\./);
  });
});

describe("an alarm that went out", () => {
  it("is to know, one a relay, and says what to do", () => {
    const [lost, refused] = decoyOffNotices([{ relay: "first", name: "travel", why: "lost" }, { relay: "0011223344556677", name: "studio", why: "refused" }]);
    expect([lost.group, lost.level, lost.hideable, refused.group]).toEqual(["know", "warning", true, "know"]);
    render(<>{lost.content}{refused.content}</>);
    expect(document.body.textContent).toMatch(/travel is no longer watched.*three dots, Watch for a break-in.*studio does not take the alarm.*install again on the VPS/);
  });
});

describe("the hash, in the relay's menu", () => {
  const relay = (decoy?: Relay["decoy"]): Relay => ({ id: "first", name: "travel", named: true, host: "m.example.com", away: { on: false }, users: [], ...(decoy === undefined ? {} : { decoy }) });
  const row = (one: Relay) => render(<TipProvider><RelayRow body={{ installed: true } as RemoteBody} relay={one} node="build-1" now={NOW} can alone busy={false} /></TipProvider>);
  const menu = () => act(async () => { fireEvent.keyDown(screen.getByRole("button", { name: "More for travel" }), { key: "Enter" }); });

  it("is taken with a code alone, the first too", async () => {
    row(relay(null));
    await menu();
    await press("menuitem", /^Watch for a break-in/);
    const go = () => screen.getByRole("button", { name: "Watch for a break-in" }) as HTMLButtonElement;
    type(/^Hash of the decoy/, `mbh1_${HASH}`);
    expect(go().disabled).toBe(true);
    type(/^Hash of the decoy/, ` ${HASH} `);
    expect(go().disabled).toBe(true);
    type(/^Six digit code/, "654321");
    refuse = { error: "remote.code_wrong", message: "that code is not right" };
    await press("button", "Watch for a break-in");
    expect(document.body.textContent).toContain("that code is not right");
    refuse = null;
    type(/^Six digit code/, "123456");
    await press("button", "Watch for a break-in");
    expect(sent.map(([, body]) => body)).toEqual(["654321", "123456"].map((code) => ({ relay: "first", hash: HASH, code })));
    expect(screen.queryByLabelText(/^Hash of the decoy/)).toBeNull();
  });

  it("leaves every use on the row, whoever marked it seen", () => {
    expect(row(relay({ listed: true, total: 12, last: NOW - 60 })).container.textContent).toMatch(/Decoy used 12 times, last (today|yesterday)/i);
  });

  it("says that an alarm went, or that the relay does not take it", async () => {
    for (const [decoy, words] of [[{ lost: true }, /no longer watched/], [{ listed: false, refused: true }, /does not take it/]] as const) {
      row(relay(decoy)); await menu();
      expect(screen.getByRole("menuitem", { name: /^Watch for/ }).textContent).toMatch(words);
      cleanup();
    }
  });

  it("is not offered with an older gateway, nor alarms where none is set", async () => {
    const { container } = row(relay());
    expect(container.textContent).not.toMatch(/decoy|break-in/);
    await menu();
    expect(screen.queryByRole("menuitem", { name: /^Watch for/ })).toBeNull();
  });
});
