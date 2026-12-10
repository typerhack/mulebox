// The one line kept in sight, above the top row on every page, and only while something stops
// work: a node that rests, a node under its reserve with nothing left to clean, every node
// stopped or paused or offline. It says the first such notice whole, with its action; more of
// them are a count that opens the panel. Everything else is behind the header's mark.

import { openNotices } from "../../state/notices";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import type { Level } from "../../lib/notices";
import { NoticeIcon, WideContext } from "./NoticeRow";
import { useNotices } from "./useNotices";

const BOX: Record<Level, string> = {
  danger: "border-danger bg-failed-soft", warning: "border-warning bg-warning-soft", calm: "border-line-strong bg-surface-2",
};

export function StopsLine() {
  const stops = useNotices().shown.filter((notice) => notice.group === "stops");
  if (!stops.length) return null;
  const first = stops[0], more = stops.length - 1;
  return (
    <section role="status" aria-label="Stops work" className={cx("flex min-w-0 flex-wrap items-start gap-x-3 gap-y-2 rounded-m border px-3 py-2", BOX[first.level])}>
      <NoticeIcon notice={first} />
      {/* Keyed: a notice that takes another's place starts from nothing, so a confirmation asked
          for one pause is never the confirmation of the next. */}
      <WideContext key={first.id} value={true}>{first.content}</WideContext>
      {more > 0 && (
        <Button aria-haspopup="dialog" onClick={openNotices}>{more} more {more === 1 ? "stops" : "stop"} work</Button>
      )}
    </section>
  );
}
