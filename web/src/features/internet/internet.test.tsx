import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { clockTime } from "../../lib/format";
import { summarize } from "../../lib/internet";
import type { Machine } from "../../lib/types";
import { machinesStore } from "../../state/live";
import { resetInternet } from "../../state/internet";
import { routeStore } from "../../state/route";
import { EMPTY_SETTINGS, settingsStore } from "../../state/settings";
import { TipProvider } from "../../ui/Tip";
import { resetNotices } from "../notices/testing";
import { Header } from "../header/Header";
import { InternetMark } from "./InternetMark";
import { NOW, SINCE, net, node } from "./internet.testing";
import { answeredSince } from "./useNetCheck";

function lay(machines: Machine[]) {
  tokenStore.set("token");
  machinesStore.set({ machines, total: machines.length, online: machines.length, free_slots: 0 });
}
const theMark = () => screen.getByRole("button", { name: /^Internet: / });
const show = (props: { phone?: boolean; beside?: boolean } = {}) => render(<TipProvider><InternetMark {...props} /></TipProvider>);

afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); machinesStore.set(null); routeStore.set(null);
  resetInternet(); resetNotices();
});

describe("the internet mark", () => {
  it("is one quiet cloud with no word while every host answers", () => {
    lay([node("build-1", net("connected"))]);
    show();
    expect(theMark().getAttribute("aria-label")).toBe("Internet: build-1 reaches the internet");
    expect(theMark().textContent).toBe("");
    expect(theMark().querySelector(".lucide-cloud")).not.toBeNull();
  });

  it("says no internet in red, with since when from 1361 px, and what was tried", () => {
    lay([node("build-1", net("out"))]);
    show();
    const words = [...theMark().querySelectorAll("span")].map((span) => [span.textContent, span.className]);
    expect(words).toEqual([["No internet", "num xl:hidden"], [`No internet since ${clockTime(SINCE)}`, "num max-xl:hidden"]]);
    expect(theMark().className).toContain("border-danger");
    expect(theMark().getAttribute("aria-label")).toContain("Tried registry-1.docker.io, pypi.org, registry.npmjs.org and github.com");
  });

  it("says partly in amber, naming what is out", () => {
    lay([node("build-1", net("partly"))]);
    show();
    expect(theMark().className).toContain("border-warning");
    expect(theMark().textContent).toBe("PartlyDocker Hub out of reach");
    expect(theMark().getAttribute("aria-label")).toContain("pypi.org, registry.npmjs.org and github.com answer");
  });

  it("is a dashed circle when the report is old, never the cloud", () => {
    lay([node("build-1", net("unknown", { stale: true, said: "connected", checked_at: NOW - 360 }))]);
    show();
    expect(theMark().querySelector(".lucide-circle-dashed")).not.toBeNull();
    expect(theMark().getAttribute("aria-label")).toBe(`Internet: Not known: build-1 last reported at ${clockTime(NOW - 360)}`);
  });

  it("is one step shorter beside a route mark, and the icon alone on a phone", () => {
    lay([node("build-1", net("out"))]);
    show({ beside: true });
    expect([...theMark().querySelectorAll("span")].map((span) => [span.textContent, span.className])).toEqual([["No internet", "num max-xl:hidden"]]);
    cleanup();
    show({ phone: true });
    expect(theMark().textContent).toBe("");
    expect(theMark().className).toContain("border-danger");
  });

  it("stands between the route mark and the notices mark in the header", () => {
    lay([node("build-1", net("connected"))]);
    routeStore.set({ state: "unreachable" });
    render(<TipProvider><Header page="queue" /></TipProvider>);
    const route = screen.getByRole("link", { name: /Open Remote access/ }), notices = screen.getByRole("button", { name: /^Notices: / });
    expect(route.compareDocumentPosition(theMark()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(theMark().compareDocumentPosition(notices) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("several nodes", () => {
  it("sums the online nodes: red only when none reaches anything, amber naming the one that does not", () => {
    const offline = node("build-3", null, { state: "offline" });
    expect(summarize([node("build-1", net("out")), node("build-2", net("out")), offline]).state).toBe("out");
    const one = summarize([node("build-1", net("connected")), node("build-2", net("out")), offline]);
    expect([one.state, one.short, one.long]).toEqual(["partly", "build-2", "build-2 has no internet"]);
    expect(one.tip).toContain("build-1 reaches it");
    const two = summarize([node("build-1", net("connected")), node("build-2", net("out")), node("build-4", net("partly"))]);
    expect([two.short, two.long]).toEqual(["2 of 3", "2 of 3 nodes partly connected or without internet"]);
    const parts = summarize([node("build-1", net("partly")), node("build-2", net("partly"))]);
    expect(parts.long).toBe("2 of 2 nodes partly connected");   // partly is said as partly
    const outs = summarize([node("build-1", net("connected")), node("build-2", net("out")), node("build-4", net("out"))]);
    expect(outs.long).toBe("2 of 3 nodes without internet");
    expect(summarize([offline]).state).toBe("unknown");
    expect(summarize([node("build-1", null)]).state).toBe("unknown");   // a worker too old to say
  });

  it("is never red while an online node is not known: it may reach the internet", () => {
    const stale = net("unknown", { stale: true, said: "connected" });
    for (const other of [node("build-2", stale), node("build-2", null)]) {
      const found = summarize([node("build-1", net("out")), other]);
      expect([found.state, found.short, found.tip]).toEqual(["partly", "build-1", `build-1 has no internet since ${clockTime(SINCE)}. build-2 not known`]);
    }
  });

  it("says only what is known: one node connected, another too old to say", () => {
    lay([node("build-1", net("connected")), node("build-2", null)]);
    show();
    expect(theMark().getAttribute("aria-label")).toBe("Internet: build-1 reaches the internet; build-2 not known");
    fireEvent.click(theMark());
    expect(screen.getByRole("dialog", { name: "Internet" }).textContent).toContain("1 of 2 online nodes reaches every host it checks; 1 not known");
  });

  it("lists each node in the panel, the one without internet open", () => {
    lay([node("build-1", net("connected")), node("build-2", net("out")), node("build-3", null, { state: "offline", last_seen: NOW - 3600 })]);
    show();
    fireEvent.click(theMark());
    const panel = screen.getByRole("dialog", { name: "Internet" });
    expect(panel.textContent).toContain("1 of 2 online nodes does not reach it all");
    const lines = panel.querySelectorAll("details");
    expect([...lines].map((line) => line.open)).toEqual([false, true, false]);
    expect(lines[1].textContent).toContain(`has no internet since ${clockTime(SINCE)}`);
    expect(lines[2].textContent).toContain("offline, last seen");
  });
});

describe("the panel", () => {
  it("says each host, what it is for and how it answered; Check now asks the node and waits for a new round", async () => {
    lay([node("build-1", net("out"))]);
    const sent = vi.fn(async (url: string) => new Response(url.endsWith("/api/session") ? '{"action_token": "token"}' : "{}"));
    vi.stubGlobal("fetch", sent);
    show();
    fireEvent.click(theMark());
    const panel = screen.getByRole("dialog", { name: "Internet" });
    const hosts = within(panel).getByRole("list", { name: "What build-1 checked" });
    expect(within(hosts).getAllByRole("listitem")[0].textContent).toBe("registry-1.docker.ioDocker Hub, imagesno answer");
    expect(panel.textContent).toContain("build-1 still answers on your network");
    expect(panel.textContent).toMatch(/Checked \d+ s ago, again every 30 s/);   // NOW is read as the file loads
    await act(async () => { fireEvent.click(within(panel).getByRole("button", { name: "Check now" })); });
    const control = sent.mock.calls.find((call) => call[0] === "/api/machines/build-1/control") as unknown as [string, RequestInit];
    expect(JSON.parse(String(control[1].body))).toEqual({ action: "check-internet" });   // the internet alone
    expect(within(panel).getByRole("button", { name: "Checking" })).toHaveProperty("disabled", true);
    act(() => lay([node("build-1", net("out", { round: 41 }))]));   // a scheduled round: not the answer
    expect(within(panel).getByRole("button", { name: "Checking" })).toHaveProperty("disabled", true);
    act(() => lay([node("build-1", net("connected", { round: 42, answers: 1, checked_at: Date.now() / 1000 }))]));
    expect(within(panel).getByRole("button", { name: "Check now" })).toHaveProperty("disabled", false);
    expect(panel.textContent).toContain("41 ms");
  });

  it("leads to the Docker mirrors when Docker Hub is out", () => {
    lay([node("build-1", net("partly"))]);
    show();
    fireEvent.click(theMark());
    const panel = screen.getByRole("dialog", { name: "Internet" });
    expect(panel.textContent).toContain("A Docker mirror can serve them meanwhile.");
    fireEvent.click(within(panel).getByRole("button", { name: "Docker mirrors" }));
    expect(settingsStore.get().at).toEqual({ cat: "mirrors" });
    expect(screen.queryByRole("dialog", { name: "Internet" })).toBeNull();
    settingsStore.set(EMPTY_SETTINGS);
  });

  it("says what was said last, marked as old, and offers no Check now while it is not known", () => {
    lay([node("build-1", net("connected", { state: "unknown", stale: true, said: "connected", checked_at: NOW - 360 }))]);
    show();
    fireEvent.click(theMark());
    const panel = screen.getByRole("dialog", { name: "Internet" });
    expect(panel.textContent).toContain(`answered at ${clockTime(NOW - 360)}`);
    expect(panel.textContent).toContain("so what it reaches now is not known");
    expect(panel.textContent).toContain("Waiting for build-1");
    expect(within(panel).getByRole("button", { name: "Check now" })).toHaveProperty("disabled", true);
  });
});

describe("an answer to Check now", () => {
  it("is a round that started after the ask, across a restart of the worker too", () => {
    expect(answeredSince({ answers: 3, boot: 5 }, { answers: 3, boot: 5 })).toBe(false);   // a round already under way
    expect(answeredSince({ answers: 3, boot: 5 }, { answers: 4, boot: 5 })).toBe(true);
    expect(answeredSince({ answers: 3, boot: 5 }, { answers: 0, boot: 9 })).toBe(false);   // started again, not asked yet
    expect(answeredSince({ answers: 3, boot: 5 }, { answers: 1, boot: 9 })).toBe(true);    // the count went back, then answered
  });
});
