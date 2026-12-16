// Retired projects on the dashboard (M33.4): Storage's Retired tab and its rows, the Retired page
// with ended retirements, the Retire confirmation (what goes, what stays, what blocks it, the
// request it sends), the Settings window's Retiring category, and the lists that leave a retired
// project out.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { projectGroups } from "../../lib/order";
import { RULES, RULES_BODY } from "../../lib/otherReads.testing";
import type { Preview, RetiredBody, Retirement } from "../../lib/retired";
import { suggestions } from "../../lib/storage";
import { body as storageBody, report } from "../../lib/storage.testing";
import { storageHref } from "../../lib/storageTabs";
import { retireDraftStore, retiredStore, saveRetire } from "../../state/retired";
import { storageStore } from "../../state/storage";
import { TipProvider } from "../../ui/Tip";
import { StoragePage } from "../storage/StoragePage";
import { RetireConfirm } from "./RetireConfirm";
import { RetiredPage } from "./RetiredPage";
import { retireNotices } from "./retireNotices";
import { RetiringPane } from "./RetiringPane";

const NOW = Math.floor(Date.now() / 1000), DAY = 86400, GB = 1e9;
const retirement = (more: Partial<Retirement>): Retirement => ({
  id: 1, project: "example-poc", why: null, by: null, origin: "dashboard", at: NOW - DAY, ended_at: null, ended_how: null,
  ended_job: null, ended_origin: null, jobs: 12, kept_files: { jobs: 0, bytes: 0 }, snapshot_bytes: 0, freed: 0, nodes: [], ...more });

const RETIRED: RetiredBody = {
  editable: true, retired: ["example-poc", "example-web"],
  retirements: [
    retirement({ id: 3, project: "example-web", why: "drill done", origin: "device alice-dev",
      by: { agent: "Claude Code", machine: "alice-dev" }, at: NOW - 3600, jobs: 40, freed: 0.9 * GB,
      nodes: [{ node: "build-1", state: "done", freed: 0.9 * GB, at: NOW - 3600, error: null },
              { node: "build-2", state: "pending", freed: null, at: null, error: null },
              { node: "build-3", state: "unsupported", freed: null, at: null, error: null }] }),
    retirement({ id: 2, project: "example-poc", why: "No job for 30 days", origin: "auto", at: NOW - 2 * DAY, freed: 3.4 * GB,
      nodes: [{ node: "build-1", state: "done", freed: 3.4 * GB, at: NOW - 2 * DAY, error: null }] }),
    retirement({ id: 1, project: "demo-site", at: NOW - 70 * DAY, ended_at: NOW - 40 * DAY, ended_how: "job",
      ended_job: "job-01EXAMPLED00031", freed: 1.3 * GB }),
  ],
  auto: { days: 30, include_kept: false, warn_days: 3,
          next: [{ project: "example-docs", last_job_at: NOW - 28 * DAY, due_at: NOW + 2 * DAY, kept_files: 2, warned: true }] },
};

const PREVIEW: Preview = {
  project: "example-docs", blockers: [], snapshot_bytes: 0.05 * GB, kept_files: { jobs: 2, bytes: 0.12 * GB }, jobs: 42,
  nodes: [{ node: "build-1", online: true, supported: true, bytes: 0.8 * GB, folders: 1, caches: 0 },
          { node: "build-2", online: false, supported: true, bytes: 0.2 * GB, folders: 1, caches: 1 }],
  total_bytes: 1.17 * GB, stays: { images: true, shared: ["browsers", "toolchains"] },
};

// The server: reads answered from what the test gives; every POST kept.
function serve(preview: Preview = PREVIEW) {
  const posts: { url: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url === "/api/session") return reply({ action_token: "token" });
    if (init?.method === "POST") {
      posts.push({ url, body: JSON.parse(String(init.body)) });
      return reply(url.endsWith("/auto") ? { auto: { ...RETIRED.auto, days: 15 } } : { retirement: RETIRED.retirements[0] });
    }
    if (url.startsWith("/api/retired/preview")) return reply(preview);
    if (url === "/api/retired") return reply(retiredStore.get().body);
    if (url === "/api/storage") return reply(storageStore.get().body);
    return reply("not here", 404);
  }));
  return posts;
}

afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); window.location.hash = "";
  retiredStore.set({ body: null, problem: null }); storageStore.set({ body: null, problem: null });
  retireDraftStore.set({ draft: {}, busy: false, problem: null });
});

describe("Storage's Retired tab", () => {
  it("lists the projects retired now with who, why and each node's part, and the rule above them", () => {
    serve();
    retiredStore.set({ body: RETIRED, problem: null });
    window.location.hash = storageHref("retired");
    storageStore.set({ body: storageBody(), problem: null });
    render(<TipProvider><StoragePage /></TipProvider>);
    expect(screen.getByRole("tab", { selected: true }).textContent).toBe("Retired2");
    const page = screen.getByRole("region", { name: "Storage" }).textContent ?? "";
    expect(page).toContain("Retires by itself after 30 days with no job, unless it has kept files.");
    expect(page).not.toContain("example-docs");  // it has kept files: the rule skips it, so never named
    expect(page).toContain("2 retired projects");
    expect(page).toContain('"drill done"');
    expect(page).toContain("Claude Code on alice-dev");
    expect(page).toContain("build-2: cleaned when it is back online");
    expect(page).toContain("build-3: runs an older mulebox, its files stay");
    expect(page).not.toContain("demo-site");  // ended: on the Retired page only
  });

  it("names the next project only when the rule would retire it, with its kept files going too", () => {
    serve();
    retiredStore.set({ body: { ...RETIRED, auto: { ...RETIRED.auto, include_kept: true } }, problem: null });
    window.location.hash = storageHref("retired");
    storageStore.set({ body: storageBody(), problem: null });
    render(<TipProvider><StoragePage /></TipProvider>);
    const page = screen.getByRole("region", { name: "Storage" }).textContent ?? "";
    expect(page).toContain("Retires by itself after 30 days with no job.");
    expect(page).toMatch(/Next: example-docs, retires .*; its kept files of 2 jobs go too\./);
  });

  it("leaves a retired project out of the Projects tab and the questions, and keeps the totals", () => {
    serve();
    const made = storageBody({ retired: ["example-docs"] });
    expect(suggestions(made.nodes[0].report, made)).toEqual([]);
    expect(suggestions(report(), storageBody())).toHaveLength(1);
    window.location.hash = storageHref("projects");
    storageStore.set({ body: made, problem: null });
    render(<TipProvider><StoragePage /></TipProvider>);
    const page = screen.getByRole("region", { name: "Storage" }).textContent ?? "";
    expect(page).toContain("example-app");
    expect(page).not.toContain("example-docs");
    expect(screen.getByRole("tab", { name: /Projects/ }).textContent).toBe("Projects1");
  });
});

describe("the notices of retiring by itself", () => {
  it("never warn of a project the rule skips", () => {
    expect(retireNotices(RETIRED.auto, true, NOW)).toEqual([]);
    expect(retireNotices({ ...RETIRED.auto, include_kept: true }, true, NOW).map((n) => n.id)).toEqual(["retire:example-docs"]);
  });
});

describe("the Retired page", () => {
  it("lists every retirement, the ended ones with how they ended", () => {
    serve();
    retiredStore.set({ body: RETIRED, problem: null });
    render(<TipProvider><RetiredPage /></TipProvider>);
    const page = document.body.textContent ?? "";
    expect(page).toContain("2 retired now, 1 brought back");
    expect(page).toContain("demo-site");
    expect(page).toContain("Brought back by a new job, D00031");
    expect(screen.getAllByRole("button", { name: /Bring back/ })).toHaveLength(2);
  });

  it("keeps every retirement in force and reads older past ones on Show older", async () => {
    const older = retirement({ id: 0, project: "old-drill", at: NOW - 400 * DAY, ended_at: NOW - 300 * DAY, ended_how: "hand" });
    vi.stubGlobal("fetch", vi.fn((url: string) => url === "/api/retired?before=1"
      ? reply({ ...RETIRED, retirements: [RETIRED.retirements[0], older], next_before: null })
      : reply("not here", 404)));
    retiredStore.set({ body: { ...RETIRED, next_before: 1 }, problem: null });
    render(<TipProvider><RetiredPage /></TipProvider>);
    expect(document.body.textContent).not.toContain("old-drill");
    fireEvent.click(screen.getByRole("button", { name: "Show older retirements" }));
    await waitFor(() => expect(document.body.textContent).toContain("old-drill"));
    expect(screen.getAllByText("example-web")).toHaveLength(1);  // one in force is never read twice
    expect(screen.queryByRole("button", { name: "Show older retirements" })).toBeNull();
  });

  it("takes its totals from the node, not from the pages read", () => {
    serve();
    retiredStore.set({ body: { ...RETIRED, next_before: 1, totals: { retirements: 250, in_force: 2, freed: 99 * GB } }, problem: null });
    render(<TipProvider><RetiredPage /></TipProvider>);
    const page = document.body.textContent ?? "";
    expect(page).toContain("2 retired now, 248 brought back");
    expect(page).toContain("250 retirements, 99.0 GB freed in all");
  });

  it("says what the coordinator could not remove, not as freed", () => {
    serve();
    const left = retirement({ id: 9, project: "example-left", left: [{ what: "kept files", job_id: "job-1", error: "read-only file system" }] });
    retiredStore.set({ body: { ...RETIRED, retirements: [left] }, problem: null });
    render(<TipProvider><RetiredPage /></TipProvider>);
    expect(document.body.textContent).toContain("Kept files of job-1 not removed on the coordinator: read-only file system; tried again within the hour");
  });

  it("brings a project back with one press", async () => {
    tokenStore.set("token");
    const posts = serve();
    retiredStore.set({ body: RETIRED, problem: null });
    render(<TipProvider><RetiredPage /></TipProvider>);
    fireEvent.click(screen.getAllByRole("button", { name: /Bring back/ })[0]);
    await waitFor(() => expect(posts).toEqual([{ url: "/api/retired/back", body: { project: "example-web" } }]));
  });
});

describe("the Retire confirmation", () => {
  it("says what goes on each node and what stays, flags kept files, and sends the reason", async () => {
    tokenStore.set("token");
    const posts = serve();
    const done = vi.fn();
    render(<TipProvider><RetireConfirm project="example-docs" onDone={done} onCancel={() => undefined} /></TipProvider>);
    const box = await screen.findByRole("group", { name: "Retire example-docs" });
    await waitFor(() => expect(box.textContent).toContain("On build-1: 1 branch folder"));
    expect(box.textContent).toContain("On build-2: 1 branch folder and its package caches, removed when it is back online");
    expect(box.textContent).toContain("Kept files of 2 jobs: they cannot be made again");
    expect(box.textContent).toContain("Its job history and logs");
    expect(box.textContent).toContain("Its Docker images");
    expect(box.textContent).not.toContain("for now");
    fireEvent.change(within(box).getByRole("textbox"), { target: { value: "finished" } });
    fireEvent.click(within(box).getByRole("button", { name: /Retire and free 1.2 GB/ }));
    await waitFor(() => expect(done).toHaveBeenCalled());
    expect(posts).toEqual([{ url: "/api/retired/retire", body: { project: "example-docs", reason: "finished" } }]);
  });

  it("names a project whose name differs only in case, as its folders go too", async () => {
    serve({ ...PREVIEW, twins: ["Example-Docs"] });
    render(<TipProvider><RetireConfirm project="example-docs" onDone={() => undefined} onCancel={() => undefined} /></TipProvider>);
    const box = await screen.findByRole("group", { name: "Retire example-docs" });
    await waitFor(() => expect(box.textContent).toContain("The folders of Example-Docs too: its name differs only in case"));
  });

  it("says what blocks it and offers no Retire button", async () => {
    serve({ ...PREVIEW, blockers: ["a job of example-docs is in the line or running"] });
    render(<TipProvider><RetireConfirm project="example-docs" onDone={() => undefined} onCancel={() => undefined} /></TipProvider>);
    expect((await screen.findByRole("alert")).textContent).toContain("a job of example-docs is in the line or running");
    expect(screen.queryByRole("button", { name: /Retire and free/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Keep it here" })).toBeTruthy();
  });
});

describe("the Retiring category of Settings", () => {
  it("shows the rule and the next projects, and saves a change on Save", async () => {
    tokenStore.set("token");
    const posts = serve();
    retiredStore.set({ body: RETIRED, problem: null });
    render(<TipProvider><RetiringPane /></TipProvider>);
    expect(screen.getByRole("radio", { name: "30 days" }).getAttribute("aria-checked")).toBe("true");
    expect(document.body.textContent).not.toContain("example-docs");  // it has kept files: skipped, never listed
    expect(document.body.textContent).toContain("No project comes near it.");
    fireEvent.click(screen.getByRole("radio", { name: "15 days" }));
    await act(async () => { expect(await saveRetire()).toBeNull(); });
    expect(posts).toEqual([{ url: "/api/retired/auto", body: { days: 15, include_kept: false } }]);
    expect(retiredStore.get().body?.auto.days).toBe(15);
  });
});

describe("the Order window's projects", () => {
  it("leaves a retired project out of the levels list and keeps its level in the rules", () => {
    const rules = { ...RULES, projects: { "example-poc": 1 } };
    const body = { ...RULES_BODY, rules, projects: ["example-app", "example-poc"], retired: ["example-poc"] };
    expect(projectGroups(body, rules).active.map((row) => row.name)).toEqual(["example-app"]);
    expect(body.rules.projects["example-poc"]).toBe(1);
  });
});
