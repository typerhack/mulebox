// What the quick lane is set by: the limit under which a job counts as quick, and how many of
// the jobs waiting now that makes quick, which moves with the limit before it is saved
// (docs/design.md, Order modes and the quick lane). Under Quick jobs first it stands under the
// choice; under Custom, under the Quick lane switch.

import { Rabbit } from "lucide-react";
import { useId } from "react";

import { limitOf, quickCount } from "../../lib/orderMode";
import type { Rules, RulesBody } from "../../lib/types";
import { editRules } from "../../state/order";
import { WithCode } from "../../ui/Code";
import { Stepper } from "../../ui/Stepper";

const LAST_RUNS = 20;  // the recent runs a job is judged on (coordinator/usual.py, RUNS)

function countText(quick: number, of: number): [string, string] {
  if (!of) return ["No job", " is waiting now"];
  if (of === 1) return ["The 1 job", quick ? " waiting now is quick" : " waiting now is not quick"];
  return [`${quick} of the ${of}`, ` jobs waiting now ${quick === 1 ? "is" : "are"} quick`];
}

export function QuickSet({ body, draft, readOnly }: { body: RulesBody; draft: Rules; readOnly: boolean }) {
  const id = useId();
  const limit = limitOf(draft), range = body.quick_limit ?? { min: 10, max: 600 };
  const count = quickCount(body.quick_now, limit);
  const [lead, rest] = count ? countText(count.quick, count.of) : ["", ""];
  return (
    <div className="quick-set">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <b id={id} className="font-semibold">Quick means under</b>
        <span className="inline-flex items-center gap-2">
          <Stepper value={limit} min={range.min} max={range.max} step={10} disabled={readOnly}
            label="Quick means under, in seconds" unit="second"
            onChange={(seconds) => editRules((rules) => ({ ...rules, quick_limit_s: seconds }))} />
          <span className="text-sm text-ink-2">seconds</span>
        </span>
      </div>
      <p className="text-sm text-ink-2">
        The longest of a job's last {LAST_RUNS} runs, and at least {body.quick_now?.min_runs ?? 3} runs. A job with no history is never quick.
      </p>
      {count && (
        <p role="status" className="flex items-start gap-1 text-sm">
          <Rabbit aria-hidden className="mt-hair size-icon-s flex-none" /><span><b className="num font-semibold">{lead}</b>{rest}</span>
        </p>
      )}
      {draft.quick_place === false && (
        <p className="text-sm text-ink-2">
          <WithCode text="The quick place is off, so a quick job goes ahead but never runs beside full slots. Turn it on with `mulebox queue rules --quick-place on`." />
        </p>
      )}
    </div>
  );
}
