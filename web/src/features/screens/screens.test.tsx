// What brings each screen up, and that the servers' own hold all they need (M36.7).

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { screenPage } from "../../../dev/screenPages";
import { App } from "../../App";
import { connStore, healthStore, queueStore } from "../../state/live";
import { Guard } from "./InPlace";
import { SERVED } from "./served";

const go = (hash: string) => { window.location.hash = hash; };
const title = () => screen.findByRole("heading", { level: 1 });

beforeEach(() => {
  vi.stubGlobal("EventSource", class { addEventListener() {} close() {} });
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  vi.stubGlobal("fetch", vi.fn(async (url: string) => new Response(url.startsWith("/api/jobs/") ? "no such job\n" : "{}",
    { status: url.startsWith("/api/jobs/") ? 404 : 503 })));
});
afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); go("");
  connStore.set({ state: "connecting", text: "" }); healthStore.set({}); queueStore.set({ ...queueStore.get(), snapshot: null });
});

it("an address that is not there, and the way back", async () => {
  go("#/nothing");
  render(<App />);
  expect((await title()).textContent).toBe("Nothing at this address");
  expect(screen.getByRole("link", { name: "Go to the queue" }).getAttribute("href")).toBe("#/");
});

it("a job nobody knows", async () => {
  go("#/job/job-01EXAMPLE");
  render(<App />);
  expect((await title()).textContent).toBe("No such job");
  expect(screen.getByRole("link", { name: "Open History" })).toBeTruthy();
});

it("a page with no queue at all, and none over a page that has one", async () => {
  render(<App />);
  connStore.set({ state: "lost", text: "Reconnecting", gone: true });
  expect((await title()).textContent).toBe("The dashboard does not answer");
  cleanup();
  queueStore.set({ ...queueStore.get(), snapshot: { now: 1, running: [], queued: [], recent: [] } });
  render(<App />);
  expect(screen.queryByText("The dashboard does not answer")).toBeNull();
});

it("a dev machine's page with a queue keeps it when its server ends, and says how to open it again", async () => {
  document.documentElement.dataset.away = JSON.stringify({ node: "build-1", device: "alice-pc" });
  queueStore.set({ ...queueStore.get(), snapshot: { now: 1, running: [], queued: [], recent: [] } });
  render(<App />);
  act(() => connStore.set({ state: "lost", text: "Reconnecting", heard: 1000, gone: true }));
  expect(screen.getByText("mulebox dashboard open")).toBeTruthy();
  expect(document.querySelector(".screen")).toBeNull();
  delete document.documentElement.dataset.away;
});

it("a fault of the page's own, until another page is opened", () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const Bad = (): never => { throw new Error("x of undefined"); };
  const { rerender, container } = render(<Guard place="a"><Bad /></Guard>);
  expect(screen.getByRole("heading").textContent).toBe("Something went wrong");
  expect(container.textContent).not.toContain("undefined");
  const reload = vi.fn();
  vi.stubGlobal("location", { reload });
  fireEvent.click(screen.getByRole("button", { name: "Load the page again" }));
  expect(reload).toHaveBeenCalled();
  rerender(<Guard place="b"><p>fine</p></Guard>);
  expect(screen.getByText("fine")).toBeTruthy();
  vi.restoreAllMocks();
});

it.each(Object.keys(SERVED))("the server's %s holds its own stylesheet and nothing the policy refuses", (name) => {
  const page = screenPage(name);
  expect(page.match(/<style>/g)).toHaveLength(1);
  expect(page).toContain("--surface-1");
  expect(page.replace(/xmlns="[^"]*"/g, "")).not.toMatch(/https?:|\sstyle=|\son\w+=/);
  expect(page.match(/<script[^>]*>/g)).toEqual(['<script src="/app/theme.js">']);
});
