// A job's one line on where it goes and why, the same on a card, a waiting row and its page
// (M27.11, part 3 of docs/design-system/m27/placement.html). An agent's pick that waits for the
// owner leads to the notices, where it is answered.

import { Bot, Lock, Route, UserRound, type LucideIcon } from "lucide-react";

import type { Job } from "../../lib/types";
import { whereLine, type WhereIcon } from "../../lib/where";
import { openNotices } from "../../state/notices";
import { cx } from "../../ui/cx";

const ICONS: Record<WhereIcon, LucideIcon> = { order: Route, agent: Bot, person: UserRound, only: Lock };

export function WhereLine({ job, className }: { job: Job; className?: string }) {
  const line = whereLine(job);
  if (!line) return null;
  const Icon = ICONS[line.icon];
  return (
    <span className={cx("flex min-w-0 items-start gap-1 text-sm text-ink-2", className)}>
      <Icon aria-hidden className="mt-hair size-icon-s flex-none" />
      <span className="min-w-0 wrap-anywhere">
        {line.before}<b className="font-mono text-xs font-medium text-ink-1">{line.node}</b>{line.after}
        {line.asks && <>. <a href="#notices" onClick={openNotices} className="font-medium text-ink-1 underline">Answer it</a></>}
      </span>
    </span>
  );
}
