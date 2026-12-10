import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { jobGroups } from "../../lib/menu";
import { body, report } from "../../lib/storage.testing";
import type { Job, Machine, Notice as Step } from "../../lib/types";
import { machinesStore, queueStore } from "../../state/live";
import { followHidden, hide, say } from "../../state/notices";
import { storageStore } from "../../state/storage";
import { TipProvider } from "../../ui/Tip";
import { NoticesMark } from "./NoticesMark";
import { StopsLine } from "./StopsLine";
import { OpenNotices, group, mark, noGroup, resetNotices } from "./testing";
import { TOAST_MS, Toasts } from "./Toasts";

const NOW = Date.now() / 1000;
const machine = (more: Partial<Machine> = {}): Machine =>
  ({ name: "build-1", state: "available", slots: 2, free_slots: 2, capabilities: [], jobs: [], ...more });
const RESTING = machine({ name: "build-2", state: "resting", free_slots: 0, health: { resting: true, withheld: [], answers: 0, checked_at: NOW - 20,
  problems: [{ check: "docker", message: "Docker does not answer", fix: "start Docker: `sudo systemctl start docker`", since: NOW - 60 }] } });
const DEV: Step = { kind: "client", level: "warning", name: "dev-2", text: "Dev machine dev-2 runs mulebox 1.97.0, the node 1.99.3.",
                    fix: "Upgrade mulebox on it: `uv tool upgrade mulebox`." };
const WORKER: Step = { kind: "worker", level: "danger", name: "build-3", text: "Worker build-3 runs mulebox 1.90.0, the coordinator 1.99.3.",
                       fix: "Run `mulebox setup build-3`." };
const job = (id: string, more: Partial<Job> = {}): Job =>
  ({ job_id: id, project: "example-app", job: "check", state: "running", kind: "job", section: "running", worker: "build-1", ...more });

function lay(machines: Machine[], notices: Step[] = [], idle = false) {
  tokenStore.set("token");
  machinesStore.set({ machines, total: machines.length, online: machines.length, free_slots: 0, notices });
  queueStore.set({ at: performance.now(), snapshot: { now: NOW, running: [job("job-a"), job("job-b", { project: "example-api", job: "test" })], queued: [], recent: [] } });
  storageStore.set({ body: body({}, report(idle ? {} : { idle: [] })), problem: null });
}
const page = () => render(<TipProvider><NoticesMark /><StopsLine /><OpenNotices /><Toasts /></TipProvider>);

afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); localStorage.clear(); tokenStore.set(undefined);
  machinesStore.set(null); queueStore.set({ snapshot: null, at: 0 }); storageStore.set({ body: null, problem: null }); resetNotices();
});

describe("the notices mark", () => {
  it("is a quiet bell when nothing waits, and opens a panel that says so", () => {
    lay([machine()]);
    render(<TipProvider><NoticesMark /></TipProvider>);
    expect(mark().getAttribute("aria-label")).toBe("Notices: Nothing waits for you");
    expect(mark().textContent).toBe("");
    fireEvent.click(mark());
    const panel = screen.getByRole("dialog", { name: "Notices" });
    expect(panel.textContent).toContain("Nothing waits for you, and nothing was done lately.");
    fireEvent.keyDown(panel, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(mark());
  });

  it("counts every notice that waits and says the worst; the panel groups them by what each asks", () => {
    lay([machine(), RESTING], [DEV, WORKER], true);
    page();
    expect(mark().getAttribute("aria-label")).toBe("Notices: 4 need you; 1 stops work");
    expect(mark().textContent).toBe("4");
    expect(group("Stops work").textContent).toContain("build-2 is resting and takes no job.");
    expect(group("To answer").textContent).toContain("example-docs has run no job on build-1 for 16 days. Clean it?");
    const know = within(group("To know")).getAllByRole("listitem");
    expect(know.map((row) => row.textContent)).toEqual([expect.stringContaining("Worker build-3"), expect.stringContaining("Dev machine dev-2")]);
    expect(within(know[1]).getByRole("button", { name: "Copy the command" }).getAttribute("title")).toBe("uv tool upgrade mulebox");
    // A worker out of step can fail jobs: it cannot be hidden; a dev machine's notice can.
    expect(within(know[0]).queryByRole("button", { name: "Hide for now" })).toBeNull();
    expect(within(know[1]).getByRole("button", { name: "Hide for now" })).toBeTruthy();
  });

  it("hides a notice until the next day, in this browser, and Show hidden brings it back", () => {
    lay([machine()], [DEV]);
    render(<TipProvider><NoticesMark /></TipProvider>);
    fireEvent.click(mark());
    const panel = screen.getByRole("dialog", { name: "Notices" });
    fireEvent.click(within(panel).getByRole("button", { name: "Hide for now" }));
    expect(mark().getAttribute("aria-label")).toBe("Notices: Nothing waits for you");
    expect(panel.textContent).toContain("1 notice hidden until tomorrow");
    expect(Object.keys(JSON.parse(localStorage.getItem("mulebox.notices.hidden") ?? "{}"))).toEqual(["step:client:dev-2"]);
    fireEvent.click(within(panel).getByRole("button", { name: "Show hidden" }));
    expect(mark().textContent).toBe("1");
  });

  it("shows a hidden notice again once its day has come", () => {
    lay([machine()], [DEV]);
    hide("step:client:dev-2", "warning", NOW - 2 * 86400);
    page();
    expect(group("To know").textContent).toContain("Dev machine dev-2");
  });
});

describe("the panel beside other tabs and the keyboard", () => {
  it("adds what it hides to what another tab hid since, and follows the other tab", () => {
    lay([machine()], [DEV]);
    page();
    const other = { "step:client:dev-9": { until: NOW + 3600, rank: 1 } };
    localStorage.setItem("mulebox.notices.hidden", JSON.stringify(other));  // another tab, after this one opened
    fireEvent.click(within(group("To know")).getByRole("button", { name: "Hide for now" }));
    expect(Object.keys(JSON.parse(localStorage.getItem("mulebox.notices.hidden") ?? "{}")).sort()).toEqual(["step:client:dev-2", "step:client:dev-9"]);
    const stop = followHidden();
    localStorage.setItem("mulebox.notices.hidden", JSON.stringify(other));  // the other tab showed dev-2 again
    act(() => { window.dispatchEvent(new StorageEvent("storage", { key: "mulebox.notices.hidden" })); });
    expect(group("To know").textContent).toContain("Dev machine dev-2");
    stop();
  });

  it("closes on Escape with the focus anywhere on the page, and gives it back to the mark", () => {
    lay([machine()], [DEV]);
    render(<TipProvider><NoticesMark /><button type="button">Queue actions</button></TipProvider>);
    fireEvent.click(mark());
    const next = screen.getByRole("button", { name: "Queue actions" });
    next.focus();  // tabbed on, out of the panel
    fireEvent.keyDown(next, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(mark());
  });

  it("lets the last confirmation of Storage's question wrap on a narrow phone", () => {
    lay([machine()], [], true);
    page();
    fireEvent.click(within(group("To answer")).getByRole("button", { name: "Clean it" }));
    expect(within(group("To answer")).getByRole("button", { name: "Remove the whole project" }).className).toContain("whitespace-normal");
  });
});

describe("the line kept in sight", () => {
  it("is absent while nothing stops work, whatever else waits", () => {
    lay([machine()], [DEV, WORKER], true);
    page();
    expect(screen.queryByRole("status", { name: "Stops work" })).toBeNull();
  });

  it("says the first notice that stops work with its action, and counts the others into the panel", () => {
    lay([RESTING, machine({ name: "build-4", state: "resting", health: { ...RESTING.health!, problems: RESTING.health!.problems } })]);
    render(<TipProvider><NoticesMark /><StopsLine /></TipProvider>);
    const line = screen.getByRole("status", { name: "Stops work" });
    expect(line.textContent).toContain("build-2 is resting and takes no job.");
    expect(within(line).getByRole("button", { name: "Check now" })).toBeTruthy();
    fireEvent.click(within(line).getByRole("button", { name: "1 more stops work" }));
    expect(screen.getByRole("dialog", { name: "Notices" }).textContent).toContain("build-4 is resting");
  });

  it("says so when every node is offline", () => {
    lay([machine({ state: "offline" }), machine({ name: "build-2", state: "offline" })]);
    page();
    expect(screen.getByRole("status", { name: "Stops work" }).textContent).toContain("All 2 nodes are offline. Jobs wait in line until a node is back.");
  });
});

describe("Storage's question among the notices", () => {
  it("leaves the notices and the count once kept, as it leaves Storage: one copy of the keeps", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => reply(url === "/api/session" ? { action_token: "token" }
      : { keeps: [{ project: "example-docs", branch: null }] })));
    lay([machine()], [], true);
    page();
    expect(mark().textContent).toBe("1");
    await act(async () => { fireEvent.click(within(group("To answer")).getByRole("button", { name: "Keep it" })); });
    expect(noGroup("To answer")).toBe(true);
    expect(mark().textContent).toBe("");
  });
});

describe("what just happened", () => {
  it("says a boost that moved to another job, in a toast and under Done lately, naming the job that lost it", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => reply(url === "/api/session" ? { action_token: "token" }
      : { job_id: "job-b", boost: true, boost_taken_from: ["job-a"] })));
    lay([machine()]);
    page();
    const boost = jobGroups(job("job-b", { project: "example-api", job: "test" }), 0).flat().find((item) => item.id === "boost");
    await act(async () => { await boost?.run(); });
    const said = "example-api / test has the boost on build-1 now. example-app / check is back to normal: one running job per machine is boosted.";
    const toast = screen.getByRole("status", { name: "What just happened" });
    expect(toast.textContent).toContain(said);
    expect(within(toast).getByRole("link", { name: "Open the job that lost it" }).getAttribute("href")).toBe("#/job/job-a");
    expect(group("Done lately").textContent).toContain(said);
    expect(mark().textContent).toBe("");  // done, not counted
    fireEvent.click(within(group("Done lately")).getByRole("button", { name: "Got it" }));
    expect(noGroup("Done lately")).toBe(true);
  });

  it("says nothing for a boost that took no other job's", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => reply(url === "/api/session" ? { action_token: "token" } : { job_id: "job-b", boost: true })));
    lay([machine()]);
    page();
    await act(async () => { await jobGroups(job("job-b"), 0).flat().find((item) => item.id === "boost")?.run(); });
    expect(screen.getByRole("status", { name: "What just happened" }).textContent).toBe("");
  });

  it("drops a toast by itself after a while, and runs its Undo", async () => {
    vi.useFakeTimers();
    const undo = vi.fn(() => Promise.resolve(null));
    render(<TipProvider><Toasts /></TipProvider>);
    act(() => { say({ head: "Kept example-docs.", undo }); say({ head: "Resumed." }); });
    const toasts = screen.getByRole("status", { name: "What just happened" });
    await act(async () => { fireEvent.click(within(toasts).getByRole("button", { name: "Undo" })); });
    expect(undo).toHaveBeenCalledOnce();
    expect(toasts.textContent).toBe("Resumed.");
    act(() => { vi.advanceTimersByTime(TOAST_MS + 10); });
    expect(toasts.textContent).toBe("");
  });
});
