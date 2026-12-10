import { act, cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { NOW } from "../../lib/storage.testing";
import { asksBody, change, lay, page, request, reset, serve } from "./testing";
import { group, mark, noGroup } from "../notices/testing";
import { groupAsks } from "../../lib/asks";
import { heldServer } from "../../lib/heldServer.testing";
import { answer, answeringStore } from "../../state/asks";
import { ARM_MS } from "./UndoButton";

afterEach(() => { cleanup(); reset(); });
const strip = () => group("To answer");
const calm = () => group("Done lately");
// Undo takes no click for its first moment (UndoButton): it starts disabled, then works.
async function clickUndo() {
  const button = within(calm()).getByRole("button", { name: "Undo" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  await act(async () => { await new Promise((done) => setTimeout(done, ARM_MS + 50)); });
  await act(async () => { fireEvent.click(within(calm()).getByRole("button", { name: "Undo" })); });
}

describe("requests among the notices", () => {
  it("is one notice per request, naming the node, the value, what mulebox holds and who asked", () => {
    lay([request()]);
    page();
    expect(within(strip()).getByRole("listitem").textContent).toContain(
      "An agent asks for 30.0 GB of space on build-1, up from 20.0 GB. mulebox holds 16.4 GB there. Asked for example-app from alice-laptop, 12 min ago.");
    for (const name of ["Approve 30.0 GB", "Review", "Decline"]) expect(within(strip()).getByRole("button", { name })).toBeTruthy();
    expect(mark().getAttribute("aria-label")).toBe("Notices: 1 needs you");
    expect(mark().textContent).toBe("1");
  });

  it("gives two requests for one node one answer, at the larger value", () => {
    lay([request(), request({ id: "ask-2", value: "24GB", project: "example-shop", asked_at: NOW - 3 * 60 })]);
    page();
    const lines = within(strip()).getAllByRole("listitem");
    expect(lines).toHaveLength(1);
    expect(lines[0].textContent).toContain("2 agents ask for up to 30.0 GB of space on build-1, up from 20.0 GB.");
    expect(lines[0].textContent).toContain("Asked for example-app and example-shop from alice-laptop, 12 min ago and 3 min ago.");
  });

  it("folds from three requests into one line with the count per node and the oldest age", () => {
    lay([request(), request({ id: "ask-2", value: "24GB", project: "example-shop", asked_at: NOW - 3 * 60 }),
         request({ id: "ask-3", node: "build-mac", value: "40GB", project: "example-ios", client: "bob-desktop", asked_at: NOW - 3600 })]);
    page();
    const lines = within(strip()).getAllByRole("listitem");
    expect(lines).toHaveLength(1);
    expect(lines[0].textContent).toContain("3 requests for more space wait for your answer. "
      + "1 for build-mac (example-ios), 2 for build-1 (example-app, example-shop). The oldest was asked 60 min ago.");
    expect(within(strip()).getByRole("button", { name: "Review all 3" })).toBeTruthy();
    expect(mark().textContent).toBe("3");  // the requests, not the one row they fold into
    fireEvent.click(within(strip()).getByRole("button", { name: "Review all 3" }));
    const dialog = screen.getByRole("dialog", { name: "Requests for more space" });
    expect(dialog.textContent).toContain("3 waiting on 2 nodes");
    expect(within(dialog).getByText("2 requests for its space, one answer")).toBeTruthy();
  });

  it("says what was decided after Approve, with Undo, and leaves the mark", async () => {
    const posts = serve();
    lay([request()]);
    page();
    await act(async () => { fireEvent.click(within(strip()).getByRole("button", { name: "Approve 30.0 GB" })); });
    expect(posts).toEqual([{ action: "answer", approve: true, node: "build-1", setting: "max_size" }]);
    expect(noGroup("To answer")).toBe(true);
    expect(mark().getAttribute("aria-label")).toBe("Notices: Nothing waits for you");
    expect(screen.getByRole("status", { name: "What just happened" }).textContent).toContain("Approved: 30.0 GB.");
    expect(calm().textContent).toContain("Approved: 30.0 GB. build-1 takes it with its next check-in; the agent reads the answer in its next command.");
    await clickUndo();
    expect(posts[1]).toEqual({ action: "undo", change: "chg-9" });
    // Undone under Done lately: its toast goes too, and with it a second Undo.
    expect(screen.getByRole("status", { name: "What just happened" }).textContent).toBe("");
  });

  it("counts requests on the mark, so a third request never makes the count smaller", () => {
    const two = [request(), request({ id: "ask-3", node: "build-mac", value: "40GB" })];
    lay(two);
    page();
    expect(mark().textContent).toBe("2");
    cleanup();
    lay([...two, request({ id: "ask-2", value: "24GB" })]);
    page();
    expect(mark().textContent).toBe("3");
    expect(strip().previousElementSibling?.textContent).toBe("To answer, 3");
  });

  it("sends one answer however the panel is closed and opened while it travels, and none for a request answered", async () => {
    const server = heldServer(() => asksBody());
    server.hold();
    const asked = request();
    lay([asked]);
    page();
    fireEvent.click(within(strip()).getByRole("button", { name: "Approve 30.0 GB" }));
    cleanup();   // the panel closed: its rows are gone
    page();      // and opened again, the answer still on its way
    const again = within(strip()).getByRole("button", { name: "Approve 30.0 GB" }) as HTMLButtonElement;
    expect(again.disabled).toBe(true);
    const group = groupAsks([asked])[0];
    expect(await answer(group, true, null)).toBe("An answer for it is on its way.");
    expect(server.posts()).toHaveLength(1);
    await server.posts()[0].answer(asksBody({ change_id: "chg-9" }));
    expect(answeringStore.get().size).toBe(0);
    // A late press for the same requests: they were answered, so nothing goes to a newer one.
    expect(await answer(group, true, null)).toBe("It was answered already.");
    expect(server.posts()).toHaveLength(1);
  });
});

describe("a change applied without asking", () => {
  it("is a line under Done lately with Undo and Got it, not counted by the mark, and Got it hides it in this browser", async () => {
    const posts = serve(asksBody({ change_id: "chg-2" }));
    lay([], [change()]);
    page();
    expect(calm().textContent).toContain("build-1 now has 30.0 GB of space for mulebox, up from 20.0 GB. "
      + "Applied without asking, as you allowed. Asked for example-app from alice-laptop, 2 min ago.");
    expect(mark().textContent).toBe("");
    await clickUndo();
    expect(posts).toEqual([{ action: "undo", change: "chg-1" }]);
    expect(calm().textContent).toContain("Undone: build-1 is back to 20.0 GB.");
    fireEvent.click(within(calm()).getByRole("button", { name: "Got it" }));
    expect(noGroup("Done lately")).toBe(true);
    expect(JSON.parse(localStorage.getItem("mulebox.asks.got-it") ?? "[]")).toEqual(["chg-1"]);
  });
});
