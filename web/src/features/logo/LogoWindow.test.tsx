import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { DEFAULT_LOGO, LOGOS } from "../../lib/logos";
import { logoStore, setLogo } from "../../lib/prefs";
import { TipProvider } from "../../ui/Tip";
import { Header } from "../header/Header";
import { LogoWindow } from "./LogoWindow";

const icons = () => [...document.head.querySelectorAll("link")].map((link) => link.getAttribute("href"));

beforeEach(() => {
  document.head.innerHTML = '<link rel="icon" href="/app/icons/c.svg?v=1.57.2"><link rel="apple-touch-icon" href="/app/icons/c-180.png?v=1.57.2">';
});
afterEach(() => { cleanup(); setLogo(DEFAULT_LOGO); localStorage.clear(); });

describe("the Logo window", () => {
  it("offers the four marks, Shoe gauge the default and in use", () => {
    render(<TipProvider><LogoWindow onClose={() => undefined} /></TipProvider>);
    const radios = screen.getAllByRole("radio");
    expect(radios).toHaveLength(LOGOS.length);
    expect((screen.getByRole("radio", { name: /Shoe gauge/ }) as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("radio", { name: /Shoe gauge/ }).closest("label")?.textContent).toContain("default");
  });

  it("keeps a choice in this browser and points the tab icons at it", () => {
    render(<TipProvider><LogoWindow onClose={() => undefined} /></TipProvider>);
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(localStorage.getItem("mulebox-logo")).toBe("a");
    expect(icons()).toEqual(["/app/icons/a.svg?v=1.57.2", "/app/icons/a-180.png?v=1.57.2"]);
    expect((screen.getByRole("radio", { name: /Ears/ }) as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByRole("radio", { name: /Shoe gauge/ }));
    expect(localStorage.getItem("mulebox-logo")).toBeNull();  // the default is not stored
    expect(icons()).toEqual(["/app/icons/c.svg?v=1.57.2", "/app/icons/c-180.png?v=1.57.2"]);
  });

  it("gives every mask on the page its own id, so two Shoe gauges draw alike", () => {
    render(<TipProvider><LogoWindow onClose={() => undefined} /></TipProvider>);
    const ids = [...document.querySelectorAll("mask")].map((mask) => mask.id);
    expect(ids.length).toBeGreaterThan(1);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("the header", () => {
  it("shows the chosen mark by the name, and opens the Logo window over the page in view", () => {
    setLogo("b");
    window.location.hash = "#/history";
    render(<TipProvider><Header page="history" /></TipProvider>);
    expect(screen.getByRole("link", { name: "mulebox" }).querySelector("svg.logo")).not.toBeNull();
    const button = screen.getByRole("button", { name: "Logo: Pack m. Choose another" });
    fireEvent.click(button);
    expect(window.location.hash).toBe("#/history");
    const window_ = screen.getByRole("dialog", { name: "Logo" });
    fireEvent.click(screen.getByRole("radio", { name: /Ears/ }));
    expect(logoStore.get()).toBe("a");
    expect(window_.isConnected).toBe(true);  // a pick keeps the window open
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(button);
  });
});
