// Escape in a find that holds text clears it and goes no further, so the window around it stays
// open with what else was set; the next Escape, in an empty find, closes the window as usual.

import type { KeyboardEvent } from "react";

export function clearOnEscape(event: KeyboardEvent<HTMLInputElement>, value: string, clear: () => void) {
  if (event.key !== "Escape" || !value) return;
  event.preventDefault();
  event.stopPropagation();
  clear();
}
