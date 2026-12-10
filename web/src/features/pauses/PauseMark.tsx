// The pause mark by a paused machine's name in the Machines box (option A of
// docs/design-system/pauses/): the pause icon in ink, who and why as its tooltip, and a press
// opens the notices, which say the rest and have Resume. The top row keeps its height.

import { Pause as PauseIcon } from "lucide-react";

import { machinePause, pausesOf } from "../../lib/pauses";
import { useQueue } from "../../state/live";
import { Tip } from "../../ui/Tip";
import { openNotices } from "../../state/notices";

export function PauseMark({ name }: { name: string }) {
  const found = machinePause(pausesOf(useQueue()), name);
  if (!found) return null;
  return (
    <Tip text={found.text}>
      <a href="#notices" onClick={openNotices} aria-label={`${found.text} Show the notices`}
        className="inline-grid min-h-ctl-s place-items-center text-ink-1 touch:min-h-ctl-touch">
        <PauseIcon aria-hidden className="status-icon size-icon-s" />
      </a>
    </Tip>
  );
}
