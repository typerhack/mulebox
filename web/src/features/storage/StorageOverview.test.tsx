import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { suggestionCount, type StorageBody } from "../../lib/storage";
import { GB, body, folder, report, withHistory } from "../../lib/storage.testing";
import { questionText, storageQuestions } from "../../lib/storageQuestions";
import { storageHref, storageTab } from "../../lib/storageTabs";
import { goneStore, removeFolders, storageStore } from "../../state/storage";
import { answerStore } from "../../state/storageAnswers";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { StoragePage } from "./StoragePage";
import { StorageQuestions } from "./StorageQuestion";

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
// The page as the header's Storage entry opens it, with the header and a second place that
// shows the same questions, as the notification center does.
const show = (shown: StorageBody, hash = "#/storage") => {
  window.location.hash = hash;
  storageStore.set({ body: shown, problem: null });
  return render(
    <TipProvider><Header page="storage" /><aside aria-label="Elsewhere"><StorageQuestions /></aside><StoragePage /></TipProvider>);
};
const tabs = () => within(screen.getByRole("tablist", { name: "Parts of Storage" }));
const panel = () => screen.getByRole("tabpanel");
const question = () => within(panel()).getByRole("group", { name: "To decide: example-docs" });

afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); window.location.hash = "";
  storageStore.set({ body: null, problem: null }); goneStore.set([]); answerStore.set(new Map());
});

describe("Storage's parts", () => {
  it("reads its tab from the address, and opens on the Overview", () => {
    expect(storageTab("#/storage")).toBe("overview");
    expect(storageTab("#/storage/docker")).toBe("docker");
    expect(storageTab("#/storage/nothing")).toBe("overview");
    expect(storageHref("history")).toBe("#/storage/history");
    show(withHistory());
    expect(tabs().getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Overview1", "Projects2", "Caches and tools", "Docker", "History", "Retired"]);
    expect(tabs().getByRole("tab", { selected: true }).textContent).toBe("Overview1");
    expect(screen.getByRole("region", { name: "Automatic cleanup" })).toBeTruthy();  // the cleanup line stays on top
  });

  it("goes to a part from its tab, from the legend and from the Overview's line", async () => {
    show(withHistory());
    fireEvent.click(tabs().getByRole("tab", { name: /Caches and tools/ }));
    await waitFor(() => expect(panel().textContent).toContain("Toolchains and browsers"));
    expect(window.location.hash).toBe("#/storage/caches");
    expect(panel().textContent).not.toContain("Cleanup history");
    expect(screen.getByRole("link", { name: /Branch folders/ }).getAttribute("href")).toBe("#/storage/projects");
    expect(screen.getByRole("link", { name: /GitHub runners/ }).getAttribute("href")).toBe("#/storage/caches");
    cleanup();
    show(withHistory());
    const parts = within(screen.getByRole("navigation", { name: "Parts, by size" })).getAllByRole("link");
    expect(parts.map((link) => link.getAttribute("href"))).toEqual(
      ["#/storage/projects", "#/storage/caches", "#/storage/caches", "#/storage/caches", "#/storage/docker", "#/storage/history"]);
    expect(parts[0].textContent).toContain("Projects3.5 GB2 projects, 5 branch folders");
    expect(parts[4].textContent).toContain("Docker9.8 GBAll of Docker on this node, not only mulebox's; 3.6 GB unused, by Docker's count");
    expect(parts[5].textContent).toContain("2 cleanups, the last 12 min ago");
  });

  it("lists the next folders to go on the Overview, soonest first", () => {
    show(body());
    const next = screen.getByRole("region", { name: "Going next" });
    expect([...next.querySelectorAll("code")].map((code) => code.textContent)).toEqual(["fix/login", "chore/deps"]);
    expect(next.textContent).toContain("Removed within a day");
  });
});

describe("Storage's questions", () => {
  it("asks once per project, whichever nodes it is idle on, and counts as the header does", () => {
    const two = body();
    two.nodes.push({ node: "build-2", online: true, report: report({ idle: [{ project: "example-docs", days: 30, size: 0.2 * GB, kept: false }] }) });
    const asked = storageQuestions(two, "build-2");
    expect(asked).toHaveLength(suggestionCount(two));
    expect(questionText(asked[0])).toBe("example-docs has run no job on build-2 for 30 days (idle on build-1 too). Clean or retire it?");
    expect(questionText(storageQuestions(two)[0])).toContain("on build-1 for 16 days");
    expect(storageQuestions(body({ keeps: [{ project: "example-docs", branch: null }] }))).toEqual([]);
  });

  it("is the Overview's first block, said in full, under the number the header shows", () => {
    show(body());
    expect(screen.getByRole("img", { name: "1 to decide" })).toBeTruthy();
    expect(panel().firstElementChild?.firstElementChild?.getAttribute("aria-label")).toBe("To decide, 1");
    expect(question().textContent).toContain("example-docs has run no job on build-1 for 16 days. Clean or retire it?");
    expect(question().textContent).toContain("It holds 800.0 MB in 1 branch folder.");
  });

  it("leaves every place, and the counts, once kept", async () => {
    const posts = serve([{ project: "example-app", branch: "main" }, { project: "example-docs", branch: null }]);
    show(body());
    expect(within(screen.getByRole("complementary", { name: "Elsewhere" })).getByRole("group", { name: "To decide: example-docs" })).toBeTruthy();
    await act(async () => { fireEvent.click(within(question()).getByRole("button", { name: "Keep it" })); });
    expect(posts).toEqual([{ url: "/api/storage/keep", body: { project: "example-docs", keep: true } }]);
    await waitFor(() => expect(screen.queryByRole("group", { name: "To decide: example-docs" })).toBeNull());
    expect(screen.queryByRole("img", { name: /to decide/ })).toBeNull();
    expect(tabs().getByRole("tab", { selected: true }).textContent).toBe("Overview");
  });

  it("lists what goes before it cleans, removes the whole project, and leaves every place", async () => {
    const posts = serve();
    show(body());
    fireEvent.click(within(question()).getByRole("button", { name: "Clean it" }));
    const ask = within(question()).getByRole("group", { name: "Clean example-docs" });
    expect(ask.textContent).toContain("Clean all of example-docs: removes its 1 branch folder");
    expect(posts).toEqual([]);
    await act(async () => { fireEvent.click(within(ask).getByRole("button", { name: "Remove the whole project" })); });
    expect(posts).toEqual([{ url: "/api/storage/remove", body: { project: "example-docs" } }]);
    await waitFor(() => expect(screen.queryByRole("group", { name: "To decide: example-docs" })).toBeNull());
    expect(screen.queryByRole("img", { name: /to decide/ })).toBeNull();
  });

  it("says how to answer from a dev machine with the controls off", () => {
    show(body({ editable: false }));
    expect(within(question()).queryByRole("button")).toBeNull();
    expect(question().textContent).toContain("mulebox project keep example-docs");
  });

  it("has no block when nothing waits", () => {
    show(body({}, report({ idle: [], projects: [{ project: "example-app", home: 0, caches: 0, folders: [folder("main-22222222", 1, 1, "latest")] }] })));
    expect(screen.queryByRole("region", { name: /To decide/ })).toBeNull();
    expect(screen.getByRole("region", { name: "Going next" }).textContent).toContain("Nothing is due to go on its own on this node.");
  });
});

// build-1 in view; the project is idle only on build-2, which is offline.
const elsewhere = (first: StorageBody["nodes"][number]["report"] = report({ idle: [], projects: [] })): StorageBody => {
  const made = body({}, first);
  made.nodes.push({ node: "build-2", online: false, report: report() });
  return made;
};

describe("a clean that cannot reach a node", () => {
  it("does not say cleaned when the only node that holds the project is offline: the question stays and says so", async () => {
    const posts = serve([], ["build-2"]);
    show(elsewhere());
    expect(question().textContent).toContain("build-2 is offline: cleaning cannot reach it until it is back online.");
    fireEvent.click(within(question()).getByRole("button", { name: "Clean it" }));
    await act(async () => { fireEvent.click(within(question()).getByRole("button", { name: "Remove the whole project" })); });
    expect(posts).toEqual([{ url: "/api/storage/remove", body: { project: "example-docs" } }]);
    await waitFor(() => expect(within(question()).getByRole("alert").textContent).toContain(
      "build-2 is offline, so nothing was removed there. Clean it again once it is back online."));
    expect(screen.getByRole("img", { name: "1 to decide" })).toBeTruthy();
  });

  it("says so for a folder too, leaves that node's list alone, and ignores an offline node that holds nothing of it", async () => {
    serve([], ["build-2"]);
    const both = elsewhere(report());
    expect(await removeFolders(both, "example-app", ["fix-login-33333333"])).toBe(
      "build-2 is offline, so nothing was removed there. Clean it again once it is back online.");
    expect(goneStore.get()).toMatchObject([{ project: "example-app", folder: "fix-login-33333333", except: ["build-2"] }]);
    goneStore.set([]);
    both.nodes.push({ node: "build-3", online: false, report: report({ at: Date.now() / 1000, projects: [], idle: [] }) });
    serve([], ["build-3"]);
    expect(await removeFolders(both, "example-app", ["fix-login-33333333"])).toBeNull();
  });
});

describe("the page around its parts", () => {
  it("keeps the tabs when the node in view sent no report, so another node's question and the history are reached", async () => {
    const made = body({}, null);
    made.nodes.push({ node: "build-2", online: true, report: report() });
    show(made);
    expect(screen.getByRole("region", { name: "Storage" }).textContent).toContain("build-1 has sent no report yet");
    expect(screen.getByRole("img", { name: "1 to decide" })).toBeTruthy();
    expect(question().textContent).toContain("example-docs has run no job on build-2 for 16 days. Clean or retire it?");
    fireEvent.click(tabs().getByRole("tab", { name: "History" }));
    await waitFor(() => expect(within(panel()).getByRole("region", { name: "Settings history" })).toBeTruthy());
    fireEvent.click(tabs().getByRole("tab", { name: "Docker" }));
    await waitFor(() => expect(panel().textContent).toBe("Nothing to list: build-1 has sent no report."));
  });

  it("takes a kept project's folders out of Going next and the Projects line at once", () => {
    const due = report();
    due.projects[0].folders[2].fate = "remove";
    const { unmount } = show(body({}, due));
    expect(screen.getByRole("navigation", { name: "Parts, by size" }).textContent).toContain("1 folder goes at the next cleanup");
    unmount();
    show(body({ keeps: [{ project: "example-app", branch: null }] }, due));
    expect(screen.getByRole("region", { name: "Going next" }).textContent).toContain("Nothing is due to go on its own on this node.");
    expect(screen.getByRole("navigation", { name: "Parts, by size" }).textContent).not.toContain("at the next cleanup");
  });

  it("keeps a clean on its way, and its failure, across a change of tab", async () => {
    let answer: (response: Response) => void = () => {};
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      if (url === "/api/session") return reply({ action_token: "token" });
      if (url === "/api/storage") return reply(storageStore.get().body);
      if (init?.method === "POST") return new Promise<Response>((resolve) => { answer = resolve; });
      return reply({ changes: [] });
    }));
    show(body());
    fireEvent.click(within(question()).getByRole("button", { name: "Clean it" }));
    await act(async () => { fireEvent.click(within(question()).getByRole("button", { name: "Remove the whole project" })); });
    fireEvent.click(tabs().getByRole("tab", { name: /Projects/ }));
    await waitFor(() => expect(panel().textContent).toContain("example-app"));
    fireEvent.click(tabs().getByRole("tab", { name: /Overview/ }));
    await waitFor(() => expect(question()).toBeTruthy());
    expect((within(question()).getByRole("button", { name: "Cleaning" }) as HTMLButtonElement).disabled).toBe(true);
    expect((within(question()).getByRole("button", { name: "Keep it" }) as HTMLButtonElement).disabled).toBe(true);
    await act(async () => { answer(await reply({ group: "grp-1", done: true, answers: [
      { node: "build-1", output: "refused: a job of the project runs\n", exit_code: 1, answered: true, lost: false }] })); });
    await waitFor(() => expect(within(question()).getByRole("alert").textContent).toContain("build-1: refused: a job of the project runs"));
    expect((within(question()).getByRole("button", { name: "Keep it" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("moves the focus with the viewer: to the tab a line led to, back to Clean it, back to Show all", async () => {
    const many = report();
    many.projects[0].folders = ["a", "b", "c", "d"].map((name, index) => folder(`${name}-0000000${index}`, 0.1, 3, "stays", index + 1));
    show(body({}, many));
    const link = within(screen.getByRole("navigation", { name: "Parts, by size" })).getByRole("link", { name: /History/ });
    link.focus();
    window.location.hash = link.getAttribute("href") ?? "";
    await waitFor(() => expect(document.activeElement?.id).toBe("tab-history"));
    fireEvent.click(tabs().getByRole("tab", { name: /Overview/ }));
    await waitFor(() => expect(question()).toBeTruthy());
    const cleanIt = within(question()).getByRole("button", { name: "Clean it" });
    fireEvent.click(cleanIt);
    const cancel = within(question()).getByRole("button", { name: "Cancel" });
    cancel.focus();
    fireEvent.click(cancel);
    expect(document.activeElement).toBe(cleanIt);
    const all = screen.getByRole("button", { name: "Show all 4" });
    fireEvent.click(all);
    fireEvent.click(within(screen.getByRole("dialog", { name: "build-1" })).getAllByRole("button", { name: "Close" })[0]);
    await waitFor(() => expect(document.activeElement).toBe(all));
  });

  it("says shared caches are kept when no project has its own, and lets a long name wrap", () => {
    const shared = report();
    shared.projects.forEach((p) => { p.caches = 0; });
    shared.shared.caches_other = GB;
    show(body({}, shared));
    const caches = within(screen.getByRole("navigation", { name: "Parts, by size" })).getAllByRole("link")[1];
    expect(caches.textContent).toContain("Package caches1.0 GBKept: caches no one project owns");
    expect(question().querySelector("p")?.className).toContain("wrap-anywhere");
  });
});

