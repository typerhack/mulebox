// A copy's state as an icon in its colour, and its age against what its project asked for.

import { CircleAlert, CircleCheck, CircleDashed, CirclePause, Clock, LoaderCircle, TriangleAlert, WifiOff, type LucideIcon } from "lucide-react";

import { NAMES, span, type FreshCopy, type FreshState } from "../../lib/freshData";
import { cx } from "../../ui/cx";

const ICONS: Record<FreshState, [LucideIcon, string]> = {
  old: [CircleAlert, "text-danger"], failed: [TriangleAlert, "text-warning"], none: [CircleDashed, "text-queued"], fetching: [LoaderCircle, "text-running"],
  waiting: [Clock, "text-queued"], fresh: [CircleCheck, "text-passed"], off: [CirclePause, "text-queued"], offline: [WifiOff, "text-cancelled"],
};

// `quiet`: the words stand beside it.
export function StateIcon({ state, small, quiet }: { state: FreshState; small?: boolean; quiet?: boolean }) {
  const [Icon, tone] = ICONS[state];
  return <Icon {...(quiet ? { "aria-hidden": true } : { role: "img", "aria-label": NAMES[state] })}
    className={cx("flex-none", small ? "size-icon-s" : "size-icon", tone, state === "fetching" && "fresh-turn")} />;
}

// From just fetched, left, to the oldest the project allows; the mark is when it is fetched again.
export function AgeBar({ copy: { age, row, state } }: { copy: FreshCopy }) {
  const part = (seconds: number) => `${Math.min(100, (seconds / row.max_age_s) * 100)}%`;
  if (age === null) return <span className="fresh-bar none" role="img" aria-label="no copy" />;
  return (
    <span className="fresh-bar" data-state={state} role="img"
      aria-label={`${span(age)} old; fetched every ${span(row.every_s)}, never used older than ${span(row.max_age_s)}`}>
      <i style={{ width: part(age) }} /><u style={{ left: part(row.every_s) }} />
    </span>
  );
}
