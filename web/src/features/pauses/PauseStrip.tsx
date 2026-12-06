// Every pause in force, a line each, above the panels on every page (the user's pick, option A
// of docs/design-system/pauses/): what is paused and the reason in the asker's own words, then
// who asked, from which dev machine and folder, since and until when, what it does to the work,
// and Resume. Shown from the moment a pause starts, also when no job waits behind it, so a
// pause is never silent. Calm, in ink: a pause is someone's choice, not a fault. Whole-node
// stops come first, as the snapshot lists them.

import { Pause as PauseIcon } from "lucide-react";

import { keyOf, pauseEffect, pausesOf, pauseTitle, whyQuoted, whyShown, type Pause } from "../../lib/pauses";
import type { Machine, QueueSnapshot } from "../../lib/types";
import { useMachines, useQueue } from "../../state/live";
import { PauseLift } from "./PauseLift";
import { PauseWho, PauseWhy } from "./PauseWho";

export const PAUSE_STRIP_ID = "pauses";

function PauseLine({ pause, snapshot, machines }: { pause: Pause; snapshot: QueueSnapshot; machines: Machine[] }) {
  const title = pauseTitle(pause, snapshot, machines);
  return (
    <li className="flex min-w-0 flex-wrap items-start gap-x-3 gap-y-2 border-line not-first:border-t not-first:pt-2">
      <div className="grid min-w-0 flex-1 basis-col-l gap-1">
        <p className="max-w-read break-words">
          <strong className="font-semibold">{title}.</strong>
          {(whyShown(pause) || pause.kind !== "node") && <> <PauseWhy pause={pause} quoted={whyQuoted(pause)} /></>}
        </p>
        <PauseWho pause={pause} />
        <p className="text-sm text-ink-2">{pauseEffect(pause, snapshot)}</p>
      </div>
      <PauseLift pause={pause} title={title} />
    </li>
  );
}

export function PauseStrip() {
  const snapshot = useQueue(), machines = useMachines()?.machines ?? [];
  const pauses = pausesOf(snapshot);
  if (!snapshot || !pauses.length) return null;
  return (
    <section id={PAUSE_STRIP_ID} role="status" aria-label="Pauses" tabIndex={-1}
      className="flex min-w-0 scroll-mt-8 items-start gap-3 rounded-m border border-line-strong bg-surface-2 px-3 py-2">
      <PauseIcon aria-hidden className="status-icon mt-px size-icon flex-none text-ink-1" />
      <ul className="grid min-w-0 flex-1 gap-2">
        {pauses.map((pause) => <PauseLine key={keyOf(pause)} pause={pause} snapshot={snapshot} machines={machines} />)}
      </ul>
    </section>
  );
}

// Brings the strip into view and gives it the focus, from a mark or a row that leads to it.
export function showPauses(event?: React.MouseEvent) {
  event?.preventDefault();
  const strip = document.getElementById(PAUSE_STRIP_ID);
  strip?.scrollIntoView({ block: "start" });
  strip?.focus({ preventScroll: true });
}
