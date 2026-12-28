import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ImageSource, ImageStats } from "../../lib/types";
import { EMPTY_SETTINGS, settingsStore } from "../../state/settings";
import { ImagesTab } from "./ImagesTab";

const row = (source: string, place: number | null, more: Partial<ImageSource> = {}): ImageSource => ({
  source, place, projects: [], left: false, asked: 10, served: 10, bytes: 1e9, unsized: 0, speed: 2e6, waited_s: 0,
  passed_on: { absent: 0, lost: 0, refused: 0, failed: 0 }, ...more });
const stats = (sources: ImageSource[], more: Partial<ImageStats> = {}): ImageStats =>
  ({ since: 1_798_000_000, hub_alone: false, unserved: 0, sources, ...more });
const show = (all?: ImageStats, today = all, range: "today" | "all" = "all") =>
  render(<ImagesTab today={today} all={all} range={range} onRange={vi.fn()} />);
const rows = () => screen.getAllByRole("row").slice(1).map((one) => one.textContent);

afterEach(() => { cleanup(); settingsStore.set(EMPTY_SETTINGS); });

describe("the Docker images tab", () => {
  it("says what each source gave, in the order asked, and what it passed on", () => {
    show(stats([
      row("m.example.com", 1, { served: 7, bytes: 3e9, waited_s: 100, passed_on: { absent: 2, lost: 1, refused: 0, failed: 0 } }),
      row("docker.io", 2, { asked: 3, served: 3 })]));
    const [first, second] = rows();
    expect(first).toContain("7 of 10");
    expect(first).toContain("75%");
    expect(first).toContain("3 to the next: 2 did not have it, 1 out of reach. Jobs waited 1m 40s for it in all.");
    expect(second).toContain("Docker Hub");
    expect(second).toContain("Served every image it was asked for.");
    expect(screen.getByText(/Every image came from one of them/)).toBeTruthy();
  });

  it("tells one that always fails, one never asked, a project's own and an unknown size", () => {
    show(stats([
      row("m.example.com", 1, { served: 0, bytes: 0, speed: null, passed_on: { absent: 0, lost: 10, refused: 0, failed: 0 } }),
      row("docker.io", 2, { unsized: 10, bytes: 0, speed: null }), row("n.example.com", 3, { asked: 0, served: 0, bytes: 0 }),
      row("p.example.com", null, { projects: ["example-app"] })], { unserved: 2 }));
    const [fails, unknown, never, own] = rows();
    expect(fails).toContain("All 10 to the next: 10 out of reach.");
    expect(unknown).toContain("Size not known");
    expect(never).toContain("Not asked.");
    expect(own).toContain("only for example-app");
    expect(own).not.toContain("%");  // no share when a size is not known
    expect(screen.getByText("2 images no source served.")).toBeTruthy();
  });

  it("compares nothing with Docker Hub alone, before the first image, or from an old node", () => {
    const { rerender } = show(stats([row("docker.io", 1, { asked: 0, served: 0 })], { hub_alone: true, since: null }));
    expect(screen.getByText("Docker Hub is the only source.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Settings, Docker mirrors" }));
    expect(settingsStore.get().at).toEqual({ cat: "mirrors" });
    const none = stats([row("docker.io", 1, { asked: 0 }), row("m.example.com", 2, { asked: 0 })]);
    rerender(<ImagesTab today={none} all={none} range="today" onRange={vi.fn()} />);
    expect(within(document.body).getByText(/Docker Hub, then m.example.com/)).toBeTruthy();
    rerender(<ImagesTab range="all" onRange={vi.fn()} />);
    expect(screen.getByText(/too old to count them/)).toBeTruthy();
  });
});
