// The one logo of every browser: a pick is sent and shown at once, another viewer's is followed, a
// refusal is put back, and this browser's old pick lasts until the node has one.

import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { DEFAULT_LOGO } from "../lib/logos";
import { logoStore, showLogo } from "../lib/prefs";
import { reply } from "../lib/heldServer.testing";
import { heardLogo, nodeLogoStore, pickLogo } from "./logo";

let sent: string[], answers: (() => Promise<Response>)[];
beforeEach(() => {
  sent = []; answers = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url === "/api/session") return reply({ action_token: "token" });
    sent.push((JSON.parse(String(init?.body)) as { logo: string }).logo);
    return (answers.shift() ?? (() => reply({ logo: "x", at: 100 + sent.length })))();
  }));
  localStorage.setItem("mulebox-logo", "a");
  showLogo("a");
});
afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); showLogo(DEFAULT_LOGO); nodeLogoStore.set({ at: null, problem: null }); });

test("this browser's own pick goes on until the node has one, which wins and drops it", () => {
  heardLogo(null); heardLogo(undefined);
  expect([logoStore.get(), localStorage.getItem("mulebox-logo")]).toEqual(["a", "a"]);
  heardLogo({ logo: "c", at: 5 });
  expect([logoStore.get(), localStorage.getItem("mulebox-logo")]).toEqual(["c", null]);
  heardLogo({ logo: "b", at: 4 });  // an answer that came late
  heardLogo({ logo: "z", at: 9 });  // a logo this page does not know
  expect(logoStore.get()).toBe("c");
});

test("a pick shows at once, and of quick ones the last stays", async () => {
  const first = pickLogo("b");
  void pickLogo("c"); void pickLogo("d");
  expect(logoStore.get()).toBe("d");
  heardLogo({ logo: "b", at: 101 });  // the first pick's own echo does not flash it back
  expect(logoStore.get()).toBe("d");
  await first;
  expect(sent).toEqual(["b", "d"]);
  expect([logoStore.get(), nodeLogoStore.get().at, localStorage.getItem("mulebox-logo")]).toEqual(["d", 102, null]);
});

test("a refused pick is put back with the reason, and the old choice kept", async () => {
  answers = [() => reply("the coordinator does not answer", 502)];
  await pickLogo("b");
  expect(logoStore.get()).toBe("a");
  expect(nodeLogoStore.get().problem).toContain("does not answer");
  expect(localStorage.getItem("mulebox-logo")).toBe("a");
});
