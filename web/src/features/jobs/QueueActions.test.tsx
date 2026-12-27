// Queue actions says what it does: while the node is asked, after its answer, and as long as it is paused.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Machine } from "../../lib/types";
import { machinesStore } from "../../state/live";
import { toastStore } from "../../state/notices";
import { QueueActions } from "./QueueActions";

const machine = (name: string, state: Machine["state"], jobs = 0): Machine =>
  ({ name, state, slots: 2, free_slots: 0, capabilities: [], jobs: Array.from({ length: jobs }, (_, at) => ({ job_id: `job-${at}` })) as Machine["jobs"] });
const show = (...machines: Machine[]) => machinesStore.set({ machines, total: machines.length, online: machines.length, free_slots: 0 });
const trigger = () => screen.getByRole("button", { name: /Actions for every machine/ });

beforeEach(() => { tokenStore.set("tok"); toastStore.set([]); });
afterEach(() => { cleanup(); machinesStore.set(null); vi.unstubAllGlobals(); });

it("says it is pausing until the node answers, sends it once, then says what it did", async () => {
  let answer = () => {};
  const fetched = vi.fn((url: string) => (url.includes("/control")
    ? new Promise<Response>((done) => { answer = () => done(new Response("{}")); })
    : Promise.resolve(new Response(JSON.stringify({ action_token: "tok" })))));
  const paused = () => fetched.mock.calls.filter(([url]) => url.includes("/control")).length;
  vi.stubGlobal("fetch", fetched);
  show(machine("build-1", "busy", 2));
  render(<QueueActions />);
  fireEvent.keyDown(trigger(), { key: "Enter" });
  fireEvent.click(await screen.findByRole("menuitem", { name: /Pause all machines/ }));
  const item = await screen.findByRole("menuitem", { name: /Pausing/ });
  expect(item.getAttribute("aria-busy")).toBe("true");
  fireEvent.click(item);
  await waitFor(() => expect(paused()).toBe(1));
  answer();
  await waitFor(() => expect(screen.queryByRole("menuitem")).toBeNull());
  expect(toastStore.get().map((said) => [said.head, said.rest])).toEqual(
    [["build-1 is paused.", "No new job starts. 2 running jobs finish first."]]);
  expect(paused()).toBe(1);
});

it("reads Paused on the button for as long as machines are paused", () => {
  show(machine("build-1", "draining", 1));
  const { rerender } = render(<QueueActions />);
  expect(trigger().textContent).toBe("Paused");
  show(machine("build-1", "draining"), machine("build-2", "busy"));
  rerender(<QueueActions />);
  expect(trigger().textContent).toBe("1 of 2 paused");
  show(machine("build-1", "available"));
  rerender(<QueueActions />);
  expect(trigger().textContent).toBe("Queue actions");
});
