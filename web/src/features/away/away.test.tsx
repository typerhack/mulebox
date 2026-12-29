// A page the dev machine serves itself, away from home (M27.22).

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { away, keyed, takeKey } from "../../lib/away";
import type { Job } from "../../lib/types";
import { connStore, healthStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { JobMenu } from "../jobs/JobMenu";
import { OnlyAtHome } from "./OnlyAtHome";

const root = document.documentElement;
const job = (more: Partial<Job>) => ({ job_id: "job-1", project: "example-app", job: "check", state: "running", kind: "job", ...more }) as Job;
const draw = (what: React.ReactElement) => render(<TipProvider>{what}</TipProvider>);

beforeEach(() => {
  root.dataset.away = JSON.stringify({ node: "build-1", device: "alice-laptop" });
  tokenStore.set(null);
  connStore.set({ state: "live", text: "Live" });
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined }));
});
afterEach(() => { cleanup(); delete root.dataset.away; tokenStore.set(undefined); vi.unstubAllGlobals(); });

describe("the page away from home", () => {
  it("is told by the page itself, and by a broken word as well", () => {
    expect(away()).toEqual({ node: "build-1", device: "alice-laptop" });
    root.dataset.away = "{";
    expect(away()).toEqual({ node: "the node", device: null });
    delete root.dataset.away;
    expect(away()).toBeNull();
  });

  it("takes its key out of the address, keeps it, and sends it with every question", () => {
    history.replaceState(null, "", "/#key=abc_1&job=job-9");
    takeKey();
    expect(location.hash).toBe("#/job/job-9");
    expect(keyed("/api/queue")).toBe("/api/queue?key=abc_1");
    expect(keyed("/api/history?limit=5")).toBe("/api/history?limit=5&key=abc_1");
    delete root.dataset.away;
    expect(keyed("/api/queue")).toBe("/api/queue");
    localStorage.clear();
    history.replaceState(null, "", "/");
  });

  it("has the views that are open from away and no settings", () => {
    draw(<Header page="queue" />);
    expect(screen.getAllByRole("link").map((a) => a.textContent).slice(1)).toEqual(["Queue", "Machines", "History"]);
    expect(screen.queryByRole("button", { name: "Settings" })).toBeNull();
    expect(screen.getByRole("button", { name: "From build-1 through the relay" }).textContent).toBe("Through the relay");
  });

  it("says why the node does not answer", () => {
    connStore.set({ state: "lost", text: "Reconnecting" });
    healthStore.set({ ok: true, problem: "away mode is off" });
    draw(<Header page="queue" />);
    fireEvent.click(screen.getByRole("button", { name: "build-1 does not answer through the relay: away mode is off" }));
    expect(screen.getByRole("dialog", { name: "Opened from away" }).textContent).toContain("away mode is off");
  });

  it("says what it leaves out, where that is, and leads to Remote access", () => {
    draw(<Header page="queue" />);
    fireEvent.click(screen.getByRole("button", { name: "From build-1 through the relay" }));
    const panel = within(screen.getByRole("dialog", { name: "Opened from away" }));
    expect(panel.getByText("Left out here")).toBeTruthy();
    expect(panel.getByText("mulebox dashboard open")).toBeTruthy();
    fireEvent.click(panel.getByRole("link", { name: "Remote access" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("offers a cancel alone, and only for a job this machine sent", async () => {
    draw(<><JobMenu job={job({ may_cancel: true })} total={0} /><JobMenu job={job({ job_id: "job-2", job: "lint", may_cancel: false })} total={0} /></>);
    const [button, ...others] = screen.getAllByRole("button");
    expect(others).toEqual([]);
    fireEvent.keyDown(button, { key: "Enter" });
    expect((await screen.findAllByRole("menuitem")).map((row) => row.querySelector("b")?.textContent ?? row.textContent))
      .toEqual(["Open its page", "Cancel job"].map((name) => expect.stringContaining(name)));
  });

  it("says of a page that it opens only at home", () => {
    draw(<OnlyAtHome at={{ node: "build-1", device: null }} name="Storage" />);
    expect(screen.getByText("Storage opens only at home")).toBeTruthy();
  });
});
