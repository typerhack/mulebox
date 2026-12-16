// History's period (M33.14, option A): Today, Yesterday, Last 7 days, Last 30 days, All and
// Custom as the design system's segmented choice, Custom with its two dates, and the count for
// the period beside them, "38 jobs today: 31 passed, 4 failed, 3 other" (lib/periods.ts).

import { PERIODS, countText, dateText, periodWords, type Counts, type Period } from "../../lib/periods";
import { Segmented } from "../../ui/Segmented";

interface Props {
  period: Period;
  from?: string;
  to?: string;
  counts: Counts | null;            // the node's count for the period; null while it loads, or from an older node
  onPeriod: (period: Period, from?: string, to?: string) => void;
}

const DATE = "h-ctl touch:h-ctl-touch min-w-0 rounded-m border border-line-strong bg-surface-1 px-2 text-base text-ink-1";

export function PeriodBar({ period, from, to, counts, onPeriod }: Props) {
  const today = dateText(new Date());
  const pick = (next: Period) => (next === "custom"
    ? onPeriod(next, from ?? today, to ?? today) : onPeriod(next));
  const said = counts ? countText(counts, periodWords(period, from, to)) : null;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
      <Segmented small label="Period" choices={PERIODS.map(([value, label]) => ({ value, label }))} value={period} onChange={pick} />
      {period === "custom" && (
        <span className="inline-flex flex-wrap items-center gap-2 text-sm text-ink-2">
          <label className="inline-flex items-center gap-2">From
            <input type="date" value={from ?? ""} max={to || undefined} className={DATE}
              onChange={(event) => onPeriod("custom", event.target.value, to)} />
          </label>
          <label className="inline-flex items-center gap-2">to
            <input type="date" value={to ?? ""} min={from || undefined} className={DATE}
              onChange={(event) => onPeriod("custom", from, event.target.value)} />
          </label>
        </span>
      )}
      {said && (
        <p role="status" className="text-sm text-ink-2 md:ml-auto">
          <b className="num text-base font-semibold text-ink-1">{said[0]}</b> {said[1]}
        </p>
      )}
    </div>
  );
}
