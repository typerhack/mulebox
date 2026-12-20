// Docker mirrors in the Settings window (M16.17, option B of docs/design-system/m16/mirrors.html):
// the lists under the category, one list as the order a job uses, the Add field's check, moves by
// keyboard and the three dots, removing Docker Hub asked first, and every edit waiting for Save.

import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { MirrorsBody } from "../../lib/mirrors";
import { asksStore } from "../../state/asks";
import { machinesStore } from "../../state/live";
import { EMPTY_MIRRORS, loadMirrors, mirrorsStore } from "../../state/mirrorEdits";
import { EMPTY_ORDER, orderStore } from "../../state/order";
import { goTo } from "../../state/settings";
import { FIND_LABEL } from "../settings/SettingsWindow";
import { page, serve } from "../settings/testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
  machinesStore.set(null);
  orderStore.set(EMPTY_ORDER);
  mirrorsStore.set(EMPTY_MIRRORS);
  asksStore.set({ body: null, problem: null });
});

const FULL: MirrorsBody = {
  node: ["docker.io", "mirror.example.com"], node_set: true,
  projects: { "example-app": ["registry.example.net:5000/hub", "docker.io"] },
  known: ["example-app", "docs-site"],
  changes: [{ project: "example-app", sources: ["registry.example.net:5000/hub", "docker.io"], by: { agent: "Claude Code", machine: "dev-1" }, origin: "device dev-1", at: 999_000 }],
  now: 1_000_000,
};

const dialog = () => screen.getByRole("dialog", { name: "Settings" });
const list = () => within(dialog()).getByRole("navigation", { name: "Settings, by category" });
const line = (name: RegExp) => within(list()).getByRole("button", { name });
const rows = (name: string) => within(within(dialog()).getByRole("list", { name })).getAllByRole("listitem").map((li) => li.textContent);

async function open(body: MirrorsBody = FULL, hold: string[] = []) {
  const sent = serve({}, hold);
  sent.live.mirrors = body;
  tokenStore.set("token");
  page();
  act(() => goTo({ cat: "mirrors" }));
  await within(dialog()).findByRole("list", { name: "every node's list, tried from the top" });
  return sent;
}

describe("Docker mirrors", () => {
  it("lists every node's, each project's own and adding one under the category", async () => {
    await open();
    expect(line(/^Docker mirrors/).textContent).toContain("1 mirror, 1 project list");
    const parts = within(list()).getByRole("group", { name: "Docker mirrors, its parts" });
    expect(within(parts).getAllByRole("button").map((b) => b.querySelector("b")?.textContent))
      .toEqual(["Every node", "example-app", "A project's own list"]);
    expect(rows("every node's list, tried from the top")).toEqual(["1docker.ioDocker Hub", "2mirror.example.com"]);
  });

  it("shows a project's list as the order its jobs use, every node's rest locked under it", async () => {
    await open();
    fireEvent.click(line(/^example-app/));
    const shown = rows("example-app's list, tried from the top");
    expect(shown).toEqual(["1registry.example.net:5000/hub", "2docker.ioDocker Hub",
      "Then every node's list, what is not named above", "3mirror.example.com"]);
    expect(within(dialog()).getByRole("img", { name: "From every node's list" })).toBeTruthy();
    expect(dialog().textContent).toContain("Claude Code on dev-1, an agent");
  });

  it("checks an address as it is typed and adds it on Save only", async () => {
    const sent = await open();
    const field = within(dialog()).getByRole("textbox", { name: "Add a mirror to every node's list" });
    const add = within(dialog()).getByRole("button", { name: "Add" }) as HTMLButtonElement;
    fireEvent.change(field, { target: { value: "http://mirror.example.com" } });
    expect(within(dialog()).getByRole("alert").textContent).toMatch(/https only/);
    expect(add.disabled).toBe(true);
    fireEvent.change(field, { target: { value: "mirror.example.com" } });
    expect(within(dialog()).getByRole("alert").textContent).toBe("Already in this list, at 2.");
    fireEvent.change(field, { target: { value: "hub.example.org" } });
    fireEvent.click(add);
    expect(rows("every node's list, tried from the top")).toHaveLength(3);
    expect(dialog().textContent).toContain("Unsaved changes in Docker mirrors of every node");
    expect(sent.filter((s) => s.url === "/api/mirrors")).toHaveLength(0);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent.filter((s) => s.url === "/api/mirrors")).toHaveLength(1));
    expect(sent.find((s) => s.url === "/api/mirrors")?.body).toEqual({ project: "", sources: ["docker.io", "mirror.example.com", "hub.example.org"], base: ["docker.io", "mirror.example.com"] });
  });

  it("moves a source by keyboard on its handle, and Discard puts it back", async () => {
    await open();
    const grip = within(dialog()).getByRole("button", { name: /^Move mirror\.example\.com, 2 of 2/ });
    fireEvent.keyDown(grip, { key: " " });
    fireEvent.keyDown(grip, { key: "ArrowUp" });
    fireEvent.keyDown(grip, { key: " " });
    expect(rows("every node's list, tried from the top")).toEqual(["1mirror.example.com", "2docker.ioDocker Hub"]);
    fireEvent.click(within(dialog()).getByRole("button", { name: "Discard" }));
    expect(rows("every node's list, tried from the top")).toEqual(["1docker.ioDocker Hub", "2mirror.example.com"]);
  });

  it("asks first before every node's list loses Docker Hub", async () => {
    await open();
    fireEvent.keyDown(within(dialog()).getByRole("button", { name: /^More for docker\.io, 1 of 2/ }), { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: /Remove from this list/ }));
    expect(screen.getByText(/Jobs will then pull only from your mirrors, never from Docker Hub/)).toBeTruthy();
    fireEvent.click(screen.getByRole("menuitem", { name: "Keep Docker Hub" }));
    expect(rows("every node's list, tried from the top")).toHaveLength(2);
    fireEvent.click(await screen.findByRole("menuitem", { name: /Remove from this list/ }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Remove Docker Hub" }));
    await waitFor(() => expect(rows("every node's list, tried from the top")).toEqual(["1mirror.example.com"]));
  });

  it("takes a project's list away on Save with no sources", async () => {
    const sent = await open();
    fireEvent.click(line(/^example-app/));
    fireEvent.click(within(dialog()).getByRole("button", { name: "Remove this list" }));
    expect(line(/^example-app/).textContent).toContain("Removed when you save");
    fireEvent.click(within(dialog()).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent.find((s) => s.url === "/api/mirrors")?.body).toEqual({ project: "example-app", sources: null, base: ["registry.example.net:5000/hub", "docker.io"] }));
  });

  it("gives a project that sent a job its own list", async () => {
    await open();
    fireEvent.click(line(/^A project's own list/));
    fireEvent.change(within(dialog()).getByRole("combobox", { name: "Project" }), { target: { value: "docs-site" } });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Give it its own list" }));
    expect(line(/^docs-site/).textContent).toContain("Nothing of its own yet");
    expect(rows("docs-site's list, tried from the top")).toEqual(["Every node's list, as nothing is named here yet",
      "1docker.ioDocker Hub", "2mirror.example.com"]);
  });

  it("says Docker Hub alone when nothing was ever set", async () => {
    await open({ node: ["docker.io"], node_set: false, projects: {}, known: [], changes: [], now: 1_000_000 });
    expect(line(/^Docker mirrors/).textContent).toContain("Docker Hub alone");
    expect(dialog().textContent).toContain("Every node pulls from Docker Hub alone.");
    expect(dialog().textContent).toContain("No changes yet.");
  });

  it("says a list changed meanwhile and sends the list an edit started from", async () => {
    const sent = await open();
    const grip = within(dialog()).getByRole("button", { name: /^Move mirror\.example\.com, 2 of 2/ });
    fireEvent.keyDown(grip, { key: " " });
    fireEvent.keyDown(grip, { key: "ArrowUp" });
    fireEvent.keyDown(grip, { key: " " });
    sent.live.mirrors = { ...FULL, node: ["docker.io", "mirror.example.com", "agent.example.com"],
      changes: [{ project: null, sources: ["docker.io", "mirror.example.com", "agent.example.com"], by: { agent: "Codex", machine: "dev-2" }, origin: "device dev-2", at: 999_500 }, ...FULL.changes] };
    await act(loadMirrors);
    expect(within(dialog()).getByText(/Changed meanwhile by Codex on dev-2, an agent/)).toBeTruthy();
    fireEvent.click(within(dialog()).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent.find((s) => s.url === "/api/mirrors")?.body)
      .toEqual({ project: "", sources: ["mirror.example.com", "docker.io"], base: ["docker.io", "mirror.example.com"] }));
  });

  it("drops an edit put back as it was, and one the node now has", async () => {
    await open();
    const grip = () => within(dialog()).getByRole("button", { name: /^Move mirror\.example\.com/ });
    for (const step of ["ArrowUp", "ArrowDown"]) {
      fireEvent.keyDown(grip(), { key: " " });
      fireEvent.keyDown(grip(), { key: step });
      fireEvent.keyDown(grip(), { key: " " });
    }
    expect(dialog().textContent).not.toContain("Unsaved changes");
    expect(mirrorsStore.get().draft.size).toBe(0);
  });

  it("puts a held row back when the list changes under it, and when its handle loses the focus", async () => {
    const sent = await open();
    const grip = within(dialog()).getByRole("button", { name: /^Move mirror\.example\.com, 2 of 2/ });
    fireEvent.keyDown(grip, { key: " " });
    fireEvent.keyDown(grip, { key: "ArrowUp" });
    sent.live.mirrors = { ...FULL, node: ["docker.io"] };
    await act(loadMirrors);
    expect(rows("every node's list, tried from the top")).toEqual(["1docker.ioDocker Hub"]);
    expect(within(dialog()).getByText("The list changed meanwhile; the row was put back.")).toBeTruthy();
    sent.live.mirrors = FULL;
    await act(loadMirrors);
    const again = within(dialog()).getByRole("button", { name: /^Move mirror\.example\.com, 2 of 2/ });
    fireEvent.keyDown(again, { key: " " });
    expect(within(dialog()).queryByRole("button", { name: /^More for docker\.io/ })).toBeNull();  // menus hide while held
    act(() => { fireEvent.blur(again); within(dialog()).getByRole("textbox").focus(); });
    await waitFor(() => expect(within(dialog()).getByRole("button", { name: /^More for docker\.io/ })).toBeTruthy());
  });

  it("starts each list with an empty Add field", async () => {
    await open();
    fireEvent.change(within(dialog()).getByRole("textbox", { name: "Add a mirror to every node's list" }), { target: { value: "half.typed" } });
    fireEvent.click(line(/^example-app/));
    expect((within(dialog()).getByRole("textbox", { name: "Add a mirror to example-app's list" }) as HTMLInputElement).value).toBe("");
  });

  it("keeps a project named like an object's built-in apart from them", async () => {
    await open({ ...FULL, projects: {}, known: ["constructor"] });
    expect(line(/^Docker mirrors/).textContent).toContain("0 project lists");
    fireEvent.click(line(/^A project's own list/));
    fireEvent.change(within(dialog()).getByRole("combobox", { name: "Project" }), { target: { value: "constructor" } });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Give it its own list" }));
    expect(line(/^constructor/).textContent).toContain("Nothing of its own yet");
  });

  it("is found by the search, by a source, and opens at that list", async () => {
    await open();
    fireEvent.change(within(dialog()).getByRole("searchbox", { name: FIND_LABEL }), { target: { value: "registry.example.net" } });
    const found = within(dialog()).getByRole("region", { name: "Found in Docker mirrors" });
    expect(within(found).getByText("example-app's own mirrors")).toBeTruthy();
    fireEvent.click(within(found).getByRole("button", { name: "Open example-app's own mirrors" }));
    expect(await within(dialog()).findByRole("list", { name: "example-app's list, tried from the top" })).toBeTruthy();
  });

  it("holds edits from Save until the node's answer is read", async () => {
    const sent = await open(FULL, ["/api/mirrors"]);
    fireEvent.change(within(dialog()).getByRole("textbox", { name: "Add a mirror to every node's list" }), { target: { value: "hub.example.org" } });
    fireEvent.click(within(dialog()).getByRole("button", { name: "Add" }));
    fireEvent.click(within(dialog()).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent.filter((s) => s.url === "/api/mirrors")).toHaveLength(1));
    expect(within(dialog()).queryByRole("textbox", { name: "Add a mirror to every node's list" })).toBeNull();
    expect(within(dialog()).queryByRole("button", { name: /^Move docker\.io/ })).toBeNull();
    sent.live.mirrors = { ...FULL, node: ["docker.io", "mirror.example.com", "hub.example.org"] };
    act(() => sent.release());
    expect(await within(dialog()).findByRole("textbox", { name: "Add a mirror to every node's list" })).toBeTruthy();
    expect(rows("every node's list, tried from the top")).toHaveLength(3);
  });
});
