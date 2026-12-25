import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DEFAULT_LOGO, LOGOS } from "../../lib/logos";
import { logoStore, showLogo } from "../../lib/prefs";
import { nodeLogoStore } from "../../state/logo";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { otherReads } from "../../lib/otherReads.testing";
import { SettingsHost } from "../settings/SettingsWindow";
import { LogoPicks } from "./LogoPicks";

const icons = () => [...document.head.querySelectorAll("link")].map((link) => link.getAttribute("href"));

let sent: string[];
beforeEach(() => {
  sent = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url !== "/api/logo") return otherReads(url) ?? Promise.resolve(new Response("{}", { status: 404 }));
    sent.push((JSON.parse(String(init?.body)) as { logo: string }).logo);
    return Promise.resolve(new Response(JSON.stringify({ logo: sent[sent.length - 1], at: sent.length })));
  }));
  document.head.innerHTML = '<link rel="icon" href="/app/icons/c.svg?v=1.57.2"><link rel="apple-touch-icon" href="/app/icons/c-180.png?v=1.57.2">';
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); showLogo(DEFAULT_LOGO); nodeLogoStore.set({ at: null, problem: null }); localStorage.clear(); });

describe("the logos to pick from", () => {
  it("offers the five marks, Mule head the default and in use", () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(LOGOS.length);
    expect((screen.getByRole("radio", { name: /Mule head/ }) as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("radio", { name: /Mule head/ }).closest("label")?.textContent).toContain("default");
  });

  it("sends a pick to the node for every browser and points the tab icons at it", async () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(icons()).toEqual(["/app/icons/a.svg?v=1.57.2", "/app/icons/a-180.png?v=1.57.2"]);
    expect((screen.getByRole("radio", { name: /Ears/ }) as HTMLInputElement).checked).toBe(true);
    await waitFor(() => expect(nodeLogoStore.get().at).toBe(1));
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));  // the one the node has: nothing to send
    expect(sent).toEqual(["a"]);
    expect(localStorage.getItem("mulebox-logo")).toBeNull();
  });

  it("gives this browser's own logo to everyone when it is pressed, while the node has none", async () => {
    showLogo("b");
    render(<TipProvider><LogoPicks /></TipProvider>);
    fireEvent.click(screen.getByRole("radio", { name: /A lowercase m/ }));
    await waitFor(() => expect(sent).toEqual(["b"]));
  });

  it("can only be read with the controls off", () => {
    render(<TipProvider><LogoPicks readOnly /></TipProvider>);
    expect(screen.getAllByRole("radio").every((radio) => radio.hasAttribute("disabled"))).toBe(true);
  });

  it("gives every mask on the page its own id, so two Shoe gauges draw alike", () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    const ids = [...document.querySelectorAll("mask")].map((mask) => mask.id);
    expect(ids.length).toBeGreaterThan(1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("the header", () => {
  it("shows the chosen mark by the name, and picks another in Settings, Logo, over the page in view", async () => {
    showLogo("b");
    window.location.hash = "#/history";
    render(<TipProvider><Header page="history" /><SettingsHost /></TipProvider>);
    expect(screen.getByRole("link", { name: "mulebox" }).querySelector("svg.logo")).not.toBeNull();
    const gear = screen.getByRole("button", { name: "Settings" });
    fireEvent.click(gear);
    expect(window.location.hash).toBe("#/history");
    const dialog = screen.getByRole("dialog", { name: "Settings" });
    fireEvent.click(within(dialog).getByRole("button", { name: /^Logo/ }));
    expect(within(dialog).getByRole("button", { name: /^Logo/ }).textContent).toContain("Pack m");
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(dialog.isConnected).toBe(true);  // a pick applies at once and keeps the window open
    expect(within(dialog).queryByRole("button", { name: "Save" })).toBeNull();  // nothing waits for Save
    expect(await within(dialog).findByText("Saved for every browser.")).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(gear);
  });
});
