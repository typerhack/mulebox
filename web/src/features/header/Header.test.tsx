import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { body, report } from "../../lib/storage.testing";
import { lookStore, setMeters, setTheme } from "../../lib/prefs";
import { connStore, healthStore } from "../../state/live";
import { storageStore } from "../../state/storage";
import { TipProvider } from "../../ui/Tip";
import { otherReads } from "../../lib/otherReads.testing";
import { EMPTY_SETTINGS, settingsStore } from "../../state/settings";
import { SettingsHost } from "../settings/SettingsWindow";
import { Header } from "./Header";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  storageStore.set({ body: null, problem: null });
  healthStore.set({});
  connStore.set({ state: "connecting", text: "Connecting" });
  setTheme("system");
  setMeters("auto");
});
const show = () => render(<TipProvider><Header page="storage" /><SettingsHost /></TipProvider>);

describe("the header's views", () => {
  it("has Storage after Machines, each with its icon", () => {
    show();
    const links = [...screen.getByRole("navigation", { name: "Views" }).querySelectorAll("a")];
    expect(links.map((link) => link.textContent)).toEqual(["Queue", "Machines", "Storage", "History", "Statistics", "Usage"]);
    expect(links.every((link) => link.querySelector("svg"))).toBe(true);
    expect(links[2].getAttribute("href")).toBe("#/storage");
    expect(links[2].getAttribute("aria-current")).toBe("page");
    expect(links[5].getAttribute("href")).toBe("#/usage");
  });

  it("counts the idle projects that wait for a word on Storage, and nothing when none does", () => {
    storageStore.set({ body: body(), problem: null });
    show();
    expect(screen.getByRole("img", { name: "1 to decide" }).textContent).toBe("1");
    cleanup();
    storageStore.set({ body: body({}, report({ idle: [] })), problem: null });
    show();
    expect(screen.queryByRole("img", { name: /to decide/ })).toBeNull();
  });
});

// Under 760px: one bar with three dots, the views on a line of their own.
describe("the header on a phone", () => {
  const phone = () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("max-width"), addEventListener() {}, removeEventListener() {} }));
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    show();
    return screen.getByRole("button", { name: "Settings and more" });
  };
  const open = (dots: HTMLElement) => {
    dots.focus();
    fireEvent.keyDown(dots, { key: "Enter" });
    return screen.getByRole("menu", { name: "Settings and more" });
  };

  it("keeps the wide header where the screen is wide: every switch in the bar, no three dots", () => {
    healthStore.set({ version: "1.94.0", sign_in: true });
    show();
    expect(screen.queryByRole("button", { name: "Settings and more" })).toBeNull();
    for (const name of [/^Meters:/, /^Theme:/, "Settings", "Sign out"]) expect(screen.getByRole("button", { name })).toBeTruthy();
    for (const name of [/^Agents/, /^Logo/]) expect(screen.queryByRole("button", { name })).toBeNull();  // in Settings now
    expect(screen.getByRole("banner").textContent).toContain("1.94.0");
  });

  it("holds the name, live and three dots in the bar, and the six views after it", () => {
    healthStore.set({ version: "1.94.0", sign_in: true });
    const dots = phone();
    expect(dots.getAttribute("aria-expanded")).toBe("false");
    expect(dots.getAttribute("aria-haspopup")).toBe("menu");
    for (const name of [/^Meters:/, /^Theme:/, "Settings", "Sign out"]) expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.getByRole("banner").textContent).not.toContain("1.94.0");
    expect(screen.getByRole("status").textContent).toBe("Connecting");
    const views = screen.getByRole("navigation", { name: "Views" });
    expect(views.querySelectorAll("a")).toHaveLength(6);
    expect(views.parentElement).toBe(screen.getByRole("banner"));  // a line of its own, not inside the bar
  });

  it("opens the menu: Settings first, the two choices of three, Sign out and the version", () => {
    healthStore.set({ version: "1.94.0", sign_in: true });
    const dots = phone(), menu = open(dots);
    expect(dots.getAttribute("aria-expanded")).toBe("true");
    expect(within(menu).getAllByRole("menuitem").map((item) => item.querySelector("b")?.textContent)).toEqual(["Settings", "Sign out"]);
    const words = (name: string) => within(within(menu).getByRole("group", { name })).getAllByRole("menuitemradio").map((part) => part.textContent);
    expect(words("Meters")).toEqual(["Auto", "Gauge", "Rainbow"]);
    expect(words("Theme")).toEqual(["System", "Light", "Dark"]);
    expect(menu.textContent).toContain("mulebox 1.94.0");
  });

  it("leaves Sign out away where the dashboard asks for no sign-in", () => {
    const menu = open(phone());
    expect(within(menu).queryByRole("menuitem", { name: "Sign out" })).toBeNull();
  });

  it("takes a theme and a meter style at once and stays open", () => {
    const menu = open(phone());
    fireEvent.click(within(menu).getByRole("menuitemradio", { name: "Dark" }));
    fireEvent.click(within(menu).getByRole("menuitemradio", { name: "Gauge" }));
    expect(lookStore.get()).toMatchObject({ mode: "dark", theme: "dark", meters: "gauge" });
    expect(within(menu).getByRole("menuitemradio", { name: "Dark" }).getAttribute("aria-checked")).toBe("true");
    expect(within(menu).getByRole("menuitemradio", { name: "System" }).getAttribute("aria-checked")).toBe("false");
    expect(screen.getByRole("menu")).toBeTruthy();
  });

  it("closes on Escape and on a press outside, the focus back on the three dots", async () => {
    const dots = phone();
    fireEvent.keyDown(open(dots), { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(dots.getAttribute("aria-expanded")).toBe("false");
    await waitFor(() => expect(document.activeElement).toBe(dots));
    open(dots);
    await act(() => new Promise((done) => setTimeout(done, 0)));  // the menu listens for a press outside from its next tick on
    fireEvent.pointerDown(document.body);
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
  });

  it("opens the Settings window from its line, where it was last, the focus back on the three dots", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => otherReads(url) ?? Promise.resolve(new Response("{}", { status: 404 }))));
    settingsStore.set({ ...EMPTY_SETTINGS, last: { cat: "look" } });
    const dots = phone();
    fireEvent.click(within(open(dots)).getByRole("menuitem", { name: /Settings/ }));
    expect(screen.queryByRole("menu")).toBeNull();
    const dialog = screen.getByRole("dialog", { name: "Settings" });
    expect(within(dialog).getByRole("button", { name: /^This browser/ })).toBeTruthy();  // the phone's list first
    fireEvent.click(within(dialog).getByRole("button", { name: /^This browser/ }));
    expect(within(dialog).getByRole("heading", { level: 2 }).textContent).toBe("This browser");
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(dots));
  });

  it("boxes the live mark while the page is not connected", () => {
    phone();
    expect(screen.getByRole("status").className).toContain("border-warning");
    cleanup();
    connStore.set({ state: "live", text: "Live" });
    phone();
    expect(screen.getByRole("status").className).not.toContain("border-warning");
  });
});
