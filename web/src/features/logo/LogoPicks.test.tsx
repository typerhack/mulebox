import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DEFAULT_LOGO, LOGOS } from "../../lib/logos";
import { logoStore, setLogo } from "../../lib/prefs";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { otherReads } from "../../lib/otherReads.testing";
import { SettingsHost } from "../settings/SettingsWindow";
import { LogoPicks } from "./LogoPicks";

const icons = () => [...document.head.querySelectorAll("link")].map((link) => link.getAttribute("href"));

beforeEach(() => {
  document.head.innerHTML = '<link rel="icon" href="/app/icons/c.svg?v=1.57.2"><link rel="apple-touch-icon" href="/app/icons/c-180.png?v=1.57.2">';
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); setLogo(DEFAULT_LOGO); localStorage.clear(); });

describe("the logos to pick from", () => {
  it("offers the five marks, Mule head the default and in use", () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(LOGOS.length);
    expect((screen.getByRole("radio", { name: /Mule head/ }) as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("radio", { name: /Mule head/ }).closest("label")?.textContent).toContain("default");
  });

  it("keeps a choice in this browser and points the tab icons at it", () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(localStorage.getItem("mulebox-logo")).toBe("a");
    expect(icons()).toEqual(["/app/icons/a.svg?v=1.57.2", "/app/icons/a-180.png?v=1.57.2"]);
    expect((screen.getByRole("radio", { name: /Ears/ }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByRole("radio", { name: /Mule head/ }));
    expect(localStorage.getItem("mulebox-logo")).toBeNull();  // the default is not stored
    expect(icons()).toEqual(["/app/icons/e.svg?v=1.57.2", "/app/icons/e-180.png?v=1.57.2"]);
  });

  it("gives every mask on the page its own id, so two Shoe gauges draw alike", () => {
    render(<TipProvider><LogoPicks /></TipProvider>);
    const ids = [...document.querySelectorAll("mask")].map((mask) => mask.id);
    expect(ids.length).toBeGreaterThan(1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("the header", () => {
  it("shows the chosen mark by the name, and picks another in Settings, This browser, over the page in view", () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => otherReads(url) ?? Promise.resolve(new Response("{}", { status: 404 }))));
    setLogo("b");
    window.location.hash = "#/history";
    render(<TipProvider><Header page="history" /><SettingsHost /></TipProvider>);
    expect(screen.getByRole("link", { name: "mulebox" }).querySelector("svg.logo")).not.toBeNull();
    const gear = screen.getByRole("button", { name: "Settings" });
    fireEvent.click(gear);
    expect(window.location.hash).toBe("#/history");
    const dialog = screen.getByRole("dialog", { name: "Settings" });
    fireEvent.click(within(dialog).getByRole("button", { name: /^This browser/ }));
    expect(dialog.textContent).toContain("Pack m in use.");
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(dialog.isConnected).toBe(true);  // a pick applies at once and keeps the window open
    expect(within(dialog).getByRole("button", { name: "Save" }).hasAttribute("disabled")).toBe(true);  // nothing waits for Save
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(gear);
  });
});
