import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { clockTime } from "../../lib/format";
import { routeWords } from "../../lib/route";
import { routeStore } from "../../state/route";
import { TipProvider } from "../../ui/Tip";
import { Header } from "./Header";
import { RouteMark } from "./RouteMark";

afterEach(() => { cleanup(); routeStore.set(null); });

describe("the remote-access route mark", () => {
  it("is absent while the node reports no route, which is every node today", () => {
    render(<TipProvider><Header page="queue" /></TipProvider>);
    expect(screen.queryByRole("link", { name: /Open Remote access/ })).toBeNull();
  });

  it("says away mode and its end in words, before the notices mark, and leads to Remote access", () => {
    const until = Date.now() / 1000 + 3600;
    routeStore.set({ state: "away", until });
    render(<TipProvider><Header page="queue" /></TipProvider>);
    const mark = screen.getByRole("link", { name: `Away until ${clockTime(until)}. Open Remote access` });
    expect(mark.getAttribute("href")).toBe("#/remote");
    expect(mark.textContent).toContain(`Away until ${clockTime(until)}`);
    const notices = screen.getByRole("button", { name: /^Notices: / });
    expect(mark.compareDocumentPosition(notices) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("keeps a quiet icon while away mode is off, the door to the page's settings and logs", () => {
    expect(routeWords({ state: "off" })).toEqual({ long: "Remote access off", short: "", look: "quiet" });
    render(<TipProvider><RouteMark route={{ state: "off" }} /></TipProvider>);
    const mark = screen.getByRole("link", { name: "Remote access off. Open Remote access" });
    expect(mark.getAttribute("href")).toBe("#/remote");
    expect(mark.textContent).toBe("");
    expect(mark.className).toContain("text-ink-2");
  });

  it("draws the relay's own icon, crossed out while off, so off and connecting never look alike", () => {
    const icon = (state: "off" | "connecting" | "away") => {
      const { container, unmount } = render(<TipProvider><RouteMark route={{ state }} /></TipProvider>);
      const svg = container.querySelector("svg")?.getAttribute("class") ?? "";
      unmount();
      return svg;
    };
    expect(icon("off")).toContain("lucide-route-off");
    expect(icon("connecting")).toMatch(/lucide-route(?!-off)/);
    expect(icon("away")).toMatch(/lucide-route(?!-off)/);
  });

  it("counts the relays where several are on, and says how many are not reached", () => {
    expect(routeWords({ state: "away", until: null, count: 2, lost: 0 })).toEqual({ long: "2 relays on", short: "2 on", look: "calm" });
    expect(routeWords({ state: "away", count: 3, lost: 1 })).toEqual({ long: "3 relays on, 1 not reached", short: "1 of 3 lost", look: "warning" });
    expect(routeWords({ state: "unreachable", count: 2, lost: 2 }).long).toBe("2 relays on, none reached");
    expect(routeWords({ state: "unknown", count: 2, lost: 0 }).look).toBe("quiet");
  });

  it("turns amber when the relay cannot be reached, and is its icon alone on a phone", () => {
    expect(routeWords({ state: "unreachable" })).toEqual({ long: "Relay unreachable", short: "Unreachable", look: "warning" });
    expect(routeWords({ state: "unknown" }).long).toBe("Relay status unknown");
    render(<TipProvider><RouteMark route={{ state: "unreachable" }} phone /></TipProvider>);
    const mark = screen.getByRole("link", { name: "Relay unreachable. Open Remote access" });
    expect(mark.textContent).toBe("");
    expect(mark.className).toContain("bg-warning-soft");
  });
});
