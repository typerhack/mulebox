// Run after every test (vite.config.ts, `setupFiles`): the Settings window and the edits it holds
// live in stores of the page, so one test's open window or unsaved edit never reaches the next.
// Imported once a test has run, not before: a test file's own mocks of the modules these import
// (state/live.test.ts mocks lib/upgraded) must come first.

import { afterEach } from "vitest";

afterEach(async () => {
  if (typeof window === "undefined") return;  // a script's test, with no page
  const [{ agentsPickStore }, { EMPTY_GATE, gateStore }, { nodeEditsStore }, { EMPTY_SETTINGS, settingsStore }, { EMPTY_SAVE, saveStore }] =
    await Promise.all([import("../state/agentsEdit"), import("../state/gateEdits"), import("../state/nodeEdits"),
                       import("../state/settings"), import("../state/settingsSave")]);
  settingsStore.set(EMPTY_SETTINGS);
  nodeEditsStore.set({});
  gateStore.set(EMPTY_GATE);
  agentsPickStore.set(null);
  saveStore.set(EMPTY_SAVE);
});
