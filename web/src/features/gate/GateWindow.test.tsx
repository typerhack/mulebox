import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as api from "../../lib/api";
import { changeText, flowText, makerText, type GateBody, type GateProject } from "../../lib/gate";
import { TipProvider } from "../../ui/Tip";
import { GateButton } from "./GateWindow";

afterEach(() => { cleanup(); vi.restoreAllMocks(); api.tokenStore.set(undefined); });

const NOW = 1_000_000;
const project = (more: Partial<GateProject>): GateProject => ({
  project: "example-app", mode: "smart", from: "default", own: null, last_asked: NOW - 3600, asked_week: 31, skipped_week: 14, ...more });

describe("the words", () => {
  it("says what a workflow does, and when it does not ask", () => {
    expect(flowText(project({}), NOW)).toMatchObject({ asks: true, head: "Its CI asks the node.", rest: "This week 14 of 31 CI jobs it asked about had passed and were skipped." });
    expect(flowText(project({ last_asked: null }), NOW).head).toBe("Its CI does not ask yet, so smart does nothing here.");
    expect(flowText(project({ last_asked: NOW - 40 * 86400 }), NOW).asks).toBe(false);
    expect(flowText(project({ mode: "standard" }), NOW).head).toBe("Every CI job runs; nothing is recorded.");
    expect(flowText(project({ mode: "standard", last_asked: null }), NOW)).toMatchObject({ asks: true, rest: "Whether its workflow asks is not known: standard records no question." });
  });

  it("names the maker and the switch", () => {
    expect(makerText({ agent: "claude-code", machine: "alice-dev" })).toBe("claude-code on alice-dev");
    expect(makerText({ person: "the dashboard", machine: "192.168.1.20" })).toBe("the dashboard");
    expect(makerText({ machine: "alice-dev" })).toBe("the terminal on alice-dev");
    expect(changeText({ project: "x", mode: null, at: 2 }, { project: "x", mode: "standard", at: 1 })).toBe("Standard to the node default");
    expect(changeText({ project: "x", mode: "smart", at: 2 }, undefined)).toBe("set to Smart");
  });
});

describe("the window", () => {
  const body: GateBody = {
    default: { mode: "smart", from: "default" }, now: NOW,
    projects: [project({}), project({ project: "docs-site", mode: "standard", from: "project",
                                      own: { mode: "standard", by: { agent: "claude-code" }, at: NOW - 60 } })],
    changes: [{ project: "docs-site", mode: "standard", by: { agent: "claude-code" }, at: NOW - 60 }],
  };

  it("lists the projects and sends a switch as the gate request", async () => {
    api.tokenStore.set("t");
    vi.spyOn(api, "getJson").mockResolvedValue(body);
    const post = vi.spyOn(api, "post").mockResolvedValue({});
    render(<TipProvider><GateButton /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "GitHub CI" }));
    await screen.findByText("docs-site", { selector: "p" });
    expect(screen.getByText(/1 of 2 projects follow it/)).toBeTruthy();
    const group = screen.getByRole("radiogroup", { name: "GitHub CI for example-app" });
    fireEvent.click(group.querySelectorAll("[role=radio]")[2]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/api/gate", { project: "example-app", mode: "standard" }));
  });

  it("cannot switch with no token", async () => {
    vi.spyOn(api, "getJson").mockResolvedValue(body);
    render(<TipProvider><GateButton /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "GitHub CI" }));
    const group = await screen.findByRole("radiogroup", { name: "GitHub CI, the node default" });
    expect(group.querySelector("[role=radio]")?.hasAttribute("disabled") || group.getAttribute("aria-disabled") === "true").toBe(true);
  });
});
