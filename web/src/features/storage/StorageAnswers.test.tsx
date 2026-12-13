// What Sol's second review found (M33.3): offline nodes that may still hold what was cleaned,
// a question that stays after a clean a node never got, answers for any project name, keeps
// that show at once in every forecast, and where the focus goes.

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { nextLine, type StorageBody } from "../../lib/storage";
import { NOW, body, folder, low, report } from "../../lib/storage.testing";
import { goneStore, removeFolders, storageStore } from "../../state/storage";
import { answerStore } from "../../state/storageAnswers";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { LowReviewHost } from "../notices/LowReview";
import { OpenNotices, group, resetNotices } from "../notices/testing";
import { GOING_NEXT_ID } from "./Overview";
import { StoragePage } from "./StoragePage";

function serve(keeps: StorageBody["keeps"] = [], offline: string[] = []) {
  const posts: { url: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url === "/api/session") return reply({ action_token: "token" });
    if (url === "/api/storage") return reply(storageStore.get().body);
    if (init?.method !== "POST") return reply({ group: "grp-1", done: true, answers: [] });
    posts.push({ url, body: JSON.parse(String(init.body)) });
    return reply(url.endsWith("/keep") ? { keeps } : { group: "grp-1", nodes: ["build-1"], offline, done: true });
  }));
  return posts;
}
// `notices`: the panel drawn open too, for what is answered there (it holds Storage's questions too).
const show = (shown: StorageBody, notices = false) => {
  window.location.hash = "#/storage";
  storageStore.set({ body: shown, problem: null });
  return render(<TipProvider><Header page="storage" />{notices && <OpenNotices />}<LowReviewHost /><StoragePage /></TipProvider>);
};
const question = (name = "example-docs") => screen.getByRole("group", { name: `To decide: ${name}` });
const clean = async (name = "example-docs") => {
  fireEvent.click(within(question(name)).getByRole("button", { name: "Clean it" }));
  await act(async () => { fireEvent.click(within(question(name)).getByRole("button", { name: "Remove the whole project" })); });
};

afterEach(() => {
  cleanup(); resetNotices(); vi.unstubAllGlobals(); tokenStore.set(undefined); window.location.hash = "";
  storageStore.set({ body: null, problem: null }); goneStore.set([]); answerStore.set(new Map());
});

describe("an offline node that was never asked", () => {
  it("may still hold the project when its report is missing or older than the last job, and the question stays", async () => {
    serve([], ["build-2"]);
    const made = body();
    made.nodes.push({ node: "build-2", online: false, report: null });
    show(made);
    await clean();
    await waitFor(() => expect(within(question()).getByRole("alert").textContent).toContain(
      "build-2 is offline and may still hold it: its last report is missing, or older than the last job. Clean it again once it is back online."));
    expect(screen.getByRole("img", { name: "1 to decide" })).toBeTruthy();
    expect(goneStore.get()).toMatchObject([{ project: "example-docs", folder: null, except: ["build-2"] }]);
    // A report older than the folder's last job is no proof either; a newer one without it is.
    const old = body();
    old.nodes.push({ node: "build-2", online: false, report: report({ at: NOW - 30 * 86400, projects: [], idle: [] }) });
    expect(await removeFolders(old, "example-app", ["fix-login-33333333"])).toContain("build-2 is offline and may still hold it");
    old.nodes[1].report = report({ at: NOW, projects: [], idle: [] });
    expect(await removeFolders(old, "example-app", ["fix-login-33333333"])).toBeNull();
  });

  it("keeps the card with what is left to do when the project is still on a node where it is not idle", async () => {
    serve([], ["build-2"]);
    const made = body();
    made.nodes.push({ node: "build-2", online: false, report: report({ idle: [] }) });  // it holds example-docs, and does not ask
    show(made);
    await clean();
    await waitFor(() => expect(within(question()).getByRole("alert").textContent).toContain("build-2 is offline, so nothing was removed there."));
    expect(screen.getByRole("img", { name: "1 to decide" })).toBeTruthy();
  });

  it("keeps a skipped branch ticked in the review window, to be removed again", async () => {
    const posts = serve([], ["build-2"]);
    const made = body({}, low());
    made.nodes.push({ node: "build-2", online: false, report: report() });
    show(made, true);
    fireEvent.click(within(group("Stops work")).getByRole("button", { name: "Review what goes" }));
    const review = screen.getByRole("dialog", { name: "build-1" });
    const before = within(review).getAllByRole("checkbox").length;
    fireEvent.click(within(review).getAllByRole("checkbox")[2]);  // leave only fix/login ticked
    await act(async () => { fireEvent.click(within(review).getByRole("button", { name: /^Remove/ })); });
    expect(posts).toEqual([{ url: "/api/storage/remove", body: { project: "example-app", branch: "fix/login" } }]);
    await waitFor(() => expect(within(review).getByRole("alert").textContent).toContain("build-2 is offline, so nothing was removed there."));
    const ticks = within(review).getAllByRole("checkbox") as HTMLInputElement[];
    expect(ticks).toHaveLength(before);
    expect(ticks[1].checked).toBe(true);
    expect((within(review).getByRole("button", { name: /^Remove/ }) as HTMLButtonElement).disabled).toBe(false);
    expect(review.querySelector(".tick-row .text-ink-2")?.className).toContain("wrap-anywhere");
  });
});

describe("answers and forecasts", () => {
  it("answers a project named like an object's own property", async () => {
    const posts = serve([{ project: "constructor", branch: null }]);
    show(body({}, report({ idle: [{ project: "constructor", days: 20, size: 1e9, kept: false }] })));
    const keep = within(question("constructor")).getByRole("button", { name: "Keep it" }) as HTMLButtonElement;
    expect(keep.disabled).toBe(false);
    expect((within(question("constructor")).getByRole("button", { name: "Clean it" }) as HTMLButtonElement).disabled).toBe(false);
    await act(async () => { fireEvent.click(keep); });
    expect(posts).toEqual([{ url: "/api/storage/keep", body: { project: "constructor", keep: true } }]);
    await waitFor(() => expect(screen.queryByRole("group", { name: "To decide: constructor" })).toBeNull());
  });

  it("leaves a kept project out of the cleanup's line and of what goes next, before a new report", () => {
    const due = report();
    due.projects[0].folders[2].fate = "remove";
    const kept = body({ keeps: [{ project: "example-app", branch: null }] }, due);
    expect(nextLine(due, NOW)).toContain("Run now removes 1 branch folder");
    expect(nextLine(due, NOW, kept)).toBe("Nothing is due to go on its own.");
    show(kept);
    expect(screen.getByRole("region", { name: "Automatic cleanup" }).textContent).toContain("Nothing is due to go on its own.");
    fireEvent.click(screen.getByRole("button", { name: "Show what goes next" }));
    expect(screen.getByRole("dialog", { name: "build-1" }).textContent).toContain("Nothing is due to go on its own on this node.");
  });

  it("puts the focus on the list's heading when a keep in the full list took its opener away, and wraps names there", async () => {
    const many = report();
    many.projects[0].folders = ["a", "b", "c", "d"].map((name, index) => folder(`${name}-0000000${index}`, 0.1, 3, "stays", index + 1));
    const made = body({}, many);
    made.branches["example-app"] = Object.fromEntries(many.projects[0].folders.map((f) => [f.folder, `fix/${f.folder[0]}`]));
    serve([{ project: "example-app", branch: "fix/a" }]);
    show(made);
    fireEvent.click(screen.getByRole("button", { name: "Show all 4" }));
    const list = screen.getByRole("dialog", { name: "build-1" });
    expect(list.querySelector(".keep-row .text-ink-2")?.className).toContain("wrap-anywhere");
    await act(async () => { fireEvent.click(within(list).getByRole("button", { name: "Keep fix/a" })); });
    await waitFor(() => expect(screen.queryByRole("button", { name: /^Show all/ })).toBeNull());
    fireEvent.click(within(list).getAllByRole("button", { name: "Close" })[0]);
    await waitFor(() => expect(document.activeElement?.id).toBe(GOING_NEXT_ID));
  });
});
