// Where the Settings window is (features/settings/): closed, or open at a place, with the button
// it was opened from, which gets the focus back when it closes. The gear in the header opens it
// on the category last open; a shortcut on a page (Order, GitHub CI, a node's settings button,
// Storage's Settings) at its own place. One window for the page, mounted once (App.tsx).

import type { Place } from "../lib/settingsCats";
import { createStore, useStore } from "../lib/store";

export interface SettingsState {
  at: Place | null;               // open here; null while closed
  last: Place;                    // where the gear opens it
  opener: HTMLElement | null;     // what opened it
}

export const EMPTY_SETTINGS: SettingsState = { at: null, last: { cat: "order" }, opener: null };
export const settingsStore = createStore<SettingsState>(EMPTY_SETTINGS);

// Opens the window at `at`, or where it was last.
export const openSettings = (at: Place | null, opener: HTMLElement | null = null) =>
  settingsStore.set((state) => ({ ...state, at: at ?? state.last, opener }));

// A move inside the open window, remembered for the gear.
export const goTo = (at: Place) => settingsStore.set((state) => ({ ...state, at, last: at }));

export const closeSettings = () =>
  settingsStore.set((state) => ({ ...state, last: state.at ?? state.last, at: null }));

// Whether the window is open from this button, for its `aria-expanded`. Read through the ref
// when the store changes, as on the first render the button is not there yet.
export const useOpenedBy = (button: { current: HTMLElement | null }) =>
  useStore(settingsStore, (state) => state.at !== null && button.current !== null && state.opener === button.current);
