// The settings button of a machine's row, with a small mark while a saved change waits for the
// node: a shortcut into the Settings window, at Nodes of this node (features/settings/). The
// focus comes back to it when the window closes.

import { Clock, Settings2 } from "lucide-react";

import { away } from "../../lib/away";
import type { Machine } from "../../lib/types";
import { IconButton } from "../../ui/Button";
import { Tip } from "../../ui/Tip";
import { useOpener } from "../settings/useOpener";

export function NodeSettingsButton({ machine }: { machine: Machine }) {
  const { ref, expanded, open } = useOpener({ cat: "nodes", part: machine.name });
  if (away()) return null;  // settings are changed at home
  return (
    <>
      {machine.settings_pending && (
        <Tip text="A settings change waits for this node">
          <span role="img" aria-label="Settings change pending" className="inline-grid place-items-center">
            <Clock aria-hidden className="status-icon size-icon-s text-queued" />
          </span>
        </Tip>
      )}
      <IconButton small ref={ref} label={`Settings of ${machine.name}`} tip="Node settings" aria-haspopup="dialog"
        aria-expanded={expanded} onClick={open}>
        <Settings2 aria-hidden className="size-icon-s" />
      </IconButton>
    </>
  );
}
