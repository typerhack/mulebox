import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "../../App";
import { tokenStore } from "../../lib/api";
import { takeKey } from "../../lib/away";
import type { AccessNews, PermissionAsk } from "../../lib/permission";
import { parseRoute } from "../../lib/router";
import { machinesStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { OpenNotices, group, noGroup, resetNotices } from "../notices/testing";
import { Toasts } from "../notices/Toasts";
import { AskPage } from "./AskPage";

const NOW = Date.now() / 1000, ID = "ask-0123456789ab";
const ask = (more: Partial<PermissionAsk> = {}): PermissionAsk => ({ id: ID, kind: "compose", about: "example-app", device: "alice-laptop",
  state: "waiting", first_asked: NOW - 60, last_asked: NOW - 60, until: NOW + 600_000, job_waits: true, ...more });
const news = (more: Partial<AccessNews> = {}): AccessNews => ({ id: "n1", at: NOW - 60, what: "compose", about: "example-app", device: "alice-laptop",
  fingerprint: "sha256:a", by: "alice-laptop from away", away: true, ...more });

let sent: { url: string; body: unknown }[] = [];
let now: PermissionAsk | null = null, refuse: { error: string; message: string } | null = null;
const answer = (status: number, body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status }));

beforeEach(() => {
  sent = []; now = null; refuse = null;
  tokenStore.set("token");
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method !== "POST") {
      if (url.startsWith("/api/session")) return answer(200, { action_token: "token" });
      return now ? answer(200, now) : Promise.resolve(new Response("there is no such question", { status: 404 }));
    }
    const body = JSON.parse(String(init.body)) as { answer?: string };
    sent.push({ url, body });
    if (refuse) return answer(409, refuse);
    if (url !== "/api/permission") return answer(200, {});
    now = ask({ ...now, state: body.answer === "allow" ? "allowed" : "declined" });
    return answer(200, now);
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); resetNotices(); machinesStore.set(null); tokenStore.set(undefined); delete document.documentElement.dataset.away; location.hash = ""; localStorage.clear(); });

const lay = (asks: PermissionAsk[], access: AccessNews[] = []) =>
  act(() => machinesStore.set({ machines: [], total: 0, online: 0, free_slots: 0, permission_asks: asks, access_news: access }));
const page = async (one: PermissionAsk | null) => {
  now = one;
  render(<TipProvider><AskPage id={ID} /></TipProvider>);
  await waitFor(() => expect(screen.queryByText("Reading the question")).toBeNull());
};
const type = (code: string) => fireEvent.change(screen.getByLabelText("Code from your authenticator app"), { target: { value: code } });
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

describe("the question's own page", () => {
  it("asks the one question, takes the code once and says that the job starts by itself", async () => {
    await page(ask());
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Let alice-laptop run compose jobs of example-app from away?");
    expect((screen.getByRole("button", { name: "Allow" }) as HTMLButtonElement).disabled).toBe(true);
    type("12a3456");
    press("Allow");
    await screen.findByText("Allowed.");
    expect(sent).toEqual([{ url: "/api/permission", body: { id: ID, answer: "allow", code: "123456" } }]);
    expect(screen.getByRole("status").textContent).toContain("starts by itself");
    expect(screen.queryByLabelText("Code from your authenticator app")).toBeNull();
  });

  it("says a wrong code in the gateway's words, clears it and keeps the question", async () => {
    refuse = { error: "remote.code_wrong", message: "that code is wrong" };
    await page(ask());
    type("111111");
    press("Allow");
    expect((await screen.findByRole("alert")).textContent).toBe("Nothing was allowed: that code is wrong");
    expect((screen.getByLabelText("Code from your authenticator app") as HTMLInputElement).value).toBe("");
  });

  it("says not now without a code, and until when it is refused", async () => {
    await page(ask());
    press("Not now");
    await screen.findByText("You said not now.");
    expect(sent[0].body).toEqual({ id: ID, answer: "not_now" });
  });

  it.each([
    [{ state: "allowed" as const }, "Already allowed."], [{ state: "declined" as const }, "You said not now."],
    [{ state: "taken_back" as const }, "Taken back."], [{ state: "ended" as const }, "This question has ended."],
  ])("a question that waits no more has no form: %o", async (more, head) => {
    await page(ask(more));
    expect(screen.getByText(head)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Allow" })).toBeNull();
  });

  it("tells the owner to send the job again when none waits, and warns of a name new to the node", async () => {
    await page(ask({ kind: "project", about: "docs-site", job_waits: false, known: false }));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Let alice-laptop send jobs of docs-site from away?");
    expect(screen.getByText("A name new to this node.")).toBeTruthy();
    type("123456");
    press("Allow for next time");
    await screen.findByText(/Now tell your agent to send the job again/);
  });

  it("one never asked, or another dev machine's, is not there", async () => {
    await page(null);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("No such question");
    expect(screen.getByRole("status").textContent).toContain(`The node has no question ${ID}. Nothing was allowed.`);
  });

  it("is read again when the live panel says that it was answered elsewhere", async () => {
    lay([ask()]);
    await page(ask());
    now = ask({ state: "allowed" });
    lay([]);
    await screen.findByText("Already allowed.");
  });

  it("is where the link leads, also from the dev machine's own way in", async () => {
    expect(parseRoute(`#/ask/${ID}`)).toEqual({ page: "ask", askId: ID });
    expect(parseRoute("#/ask/example-app")).toEqual({ page: "missing" });
    document.documentElement.dataset.away = '{"node": "build-1", "device": "alice-laptop"}';
    location.hash = `#key=abc&ask=${ID}`;
    takeKey();
    expect(location.hash).toBe(`#/ask/${ID}`);
    now = ask();
    vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
    render(<App />);
    expect(await screen.findByText(/You opened this from away, through the relay/)).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Views" })).toBeNull();
  });
});

const notices = () => render(<TipProvider><OpenNotices /><Toasts /></TipProvider>);

describe("the notices", () => {
  it("a question is answered under To answer, and leaves it", async () => {
    now = ask({ id: "ask-aaaaaaaaaaaa" });
    lay([now]);
    notices();
    expect(within(group("To answer")).getByText("Let alice-laptop run compose jobs of example-app from away?")).toBeTruthy();
    type("123456");
    press("Allow");
    await waitFor(() => expect(noGroup("To answer")).toBe(true));
    expect(screen.getAllByText("alice-laptop may now run compose jobs of example-app from away.").length).toBeGreaterThan(0);
  });

  it("with two questions each opens on its own", () => {
    lay([ask(), ask({ id: "ask-ffffffffffff", kind: "project", about: "docs-site" })]);
    notices();
    expect(screen.queryByLabelText("Code from your authenticator app")).toBeNull();
    fireEvent.click(screen.getAllByRole("button", { name: "Answer" })[1]);
    expect(screen.getAllByLabelText("Code from your authenticator app")).toHaveLength(1);
  });

  it("what was allowed from away is taken back with no code, or seen", async () => {
    lay([], [news(), news({ id: "n2", what: "project", about: "docs-site" })]);
    notices();
    const know = within(group("To know"));
    expect(know.getByText("alice-laptop may now do more from away.")).toBeTruthy();
    fireEvent.click(know.getByRole("button", { name: "Take back: docs-site, its jobs" }));
    await waitFor(() => expect(screen.queryByText("docs-site")).toBeNull());
    expect(sent[0]).toEqual({ url: "/api/permission/take", body: { fingerprint: "sha256:a", kind: "project", project: "docs-site" } });
    expect(within(group("To know")).getByText("alice-laptop may now run compose jobs of example-app from away.")).toBeTruthy();
    press("Seen");
    await waitFor(() => expect(noGroup("To know")).toBe(true));
    expect(sent[1]).toEqual({ url: "/api/permission/seen", body: { ids: ["n1"] } });
  });

  it("a lock-out and a revoked dev machine are told, each with the way to Remote access", () => {
    lay([], [news({ id: "n3", what: "locked", about: null }), news({ id: "n4", what: "revoked", about: null, device: "alice-old-laptop", fingerprint: "sha256:o" })]);
    notices();
    const know = within(group("To know"));
    expect(know.getByText("Codes from alice-laptop were locked after wrong tries.")).toBeTruthy();
    expect(know.getByText("alice-old-laptop was revoked from away.")).toBeTruthy();
    expect(know.getAllByRole("link", { name: "Open Remote access" })).toHaveLength(2);
  });
});
