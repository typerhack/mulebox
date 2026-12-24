import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { healthStore } from "./live";
import { startSeen } from "./seen";

let stop = () => {}, now = 0;
const asked = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));

beforeEach(() => {
  asked.mockClear(); now = 1000;
  vi.stubGlobal("fetch", asked);
  vi.spyOn(performance, "now").mockImplementation(() => now);
  stop = startSeen();
});
afterEach(() => { stop(); healthStore.set({}); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

const move = () => document.dispatchEvent(new Event("pointermove"));

it("tells the server a person is here, at most once an hour", () => {
  healthStore.set({ sign_in: true });
  expect(asked).not.toHaveBeenCalled();  // an open page alone is no use
  move(); move();
  document.dispatchEvent(new Event("keydown"));
  expect(asked).toHaveBeenCalledTimes(1);
  expect(asked).toHaveBeenCalledWith("/seen", { method: "POST" });
  now += 3_600_000;
  move();
  expect(asked).toHaveBeenCalledTimes(2);
});

it("says nothing where no sign-in is asked for", () => {
  healthStore.set({ sign_in: false });
  move();
  expect(asked).not.toHaveBeenCalled();
});
