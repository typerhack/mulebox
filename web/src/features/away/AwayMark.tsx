// In the place of the remote-access mark (header/RouteMark.tsx) on a page opened away from home: that
// it comes through the relay. It leads nowhere, as remote access is set up at home; its tooltip says
// what the page leaves out, or, while the node does not answer, why.

import { Route, Unplug } from "lucide-react";

import type { Away } from "../../lib/away";
import { useStore } from "../../lib/store";
import { connStore, healthStore } from "../../state/live";
import { cx } from "../../ui/cx";
import { Tip } from "../../ui/Tip";

export function AwayMark({ at, phone }: { at: Away; phone?: boolean }) {
  const lost = useStore(connStore).state === "lost", why = useStore(healthStore).problem;
  const Icon = lost ? Unplug : Route;
  const text = lost ? `${at.node} does not answer through the relay${why ? `: ${why}` : ""}`
    : `From ${at.node} through the relay. Settings, storage and other jobs' controls are there at home.`;
  return (
    <Tip text={text}>
      <span tabIndex={0} role="note" aria-label={text}
        className={cx("inline-flex h-ctl-icon flex-none items-center justify-center gap-1 rounded-m border text-sm font-medium whitespace-nowrap",
                      phone ? "h-ctl-s w-ctl-s" : "px-2", lost ? "border-warning bg-warning-soft text-ink-1" : "border-line-strong bg-surface-1 text-ink-1")}>
        <Icon aria-hidden className={cx("status-icon size-icon", lost && "text-warning")} />
        {!phone && <span>{lost ? "No answer" : "Through the relay"}</span>}
      </span>
    </Tip>
  );
}
