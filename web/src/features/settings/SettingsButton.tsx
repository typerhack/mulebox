// The gear in the header (Lucide `settings`; a node's own button keeps `settings-2`): opens the
// Settings window on the category last open. It took the place of the Agents and Logo buttons,
// whose choices are in the window now; Meters and Theme stay in the bar as one press each.

import { Settings } from "lucide-react";

import { IconButton } from "../../ui/Button";
import { useOpener } from "./useOpener";

export function SettingsButton() {
  const { ref, expanded, open } = useOpener(null);
  return (
    <IconButton ref={ref} label="Settings" aria-haspopup="dialog" aria-expanded={expanded} onClick={open}
      className={expanded ? "bg-surface-3" : undefined}>
      <Settings aria-hidden className="size-icon" />
    </IconButton>
  );
}
