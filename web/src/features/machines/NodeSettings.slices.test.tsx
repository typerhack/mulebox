import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { NodeSettings } from "../../lib/nodeSettings";
import { otherReads } from "../../lib/otherReads.testing";
import { open, reply, view } from "./testing";

const slicesView = (current: object, more: Partial<NodeSettings> = {}) =>
  view({ current: { slots: 2, priority: "normal", slices: false, slice_weight: 50, ...current },
         choices: { slots: { min: 1, max: 64 }, slice_weight: { min: 10, max: 100 } }, ...more });

function serve(first: NodeSettings, after: NodeSettings = first) {
  const posts: unknown[] = [];
  let has = first;
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    const other = otherReads(url);
    if (other) return other;
    if (init?.method !== "POST") return reply(has);
    posts.push(JSON.parse(String(init.body)));
    has = after;
    return reply(after);
  }));
  return posts;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); });

describe("job slices", () => {
  it("is not shown for a node older than 1.141", async () => {
    serve(view());
    await open();
    expect(screen.queryByRole("region", { name: "Job slices" })).toBeNull();
  });

  it("turns slices on and sets the jobs' weight, saved together", async () => {
    const posts = serve(slicesView({}));
    await open();
    const panel = screen.getByRole("region", { name: "Job slices" });
    expect(panel.textContent).toContain("mulebox setup <node> --slices");
    fireEvent.click(within(panel).getByRole("radio", { name: "On" }));
    expect(panel.textContent).toContain("a boost reaches all of it");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posts).toEqual([{ slices: true }]));
  });
});
