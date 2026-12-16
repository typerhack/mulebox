// What every way into the Settings window shares (the gear, and each shortcut left on a page):
// a ref for the button, so the focus comes back to it when the window closes, whether the window
// is open from it (`aria-expanded`), and a press that opens it at the button's own place, or
// where it was last when none is named.

import { useRef } from "react";

import type { Place } from "../../lib/settingsCats";
import { closeSettings, openSettings, useOpenedBy } from "../../state/settings";

export function useOpener<T extends HTMLElement = HTMLButtonElement>(at: Place | null) {
  const ref = useRef<T>(null);
  const expanded = useOpenedBy(ref);
  const open = () => (expanded ? closeSettings() : openSettings(at, ref.current));
  return { ref, expanded, open };
}
