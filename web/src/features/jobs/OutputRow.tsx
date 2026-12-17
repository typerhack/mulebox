// A running card with no progress bar says the job is alive (M33.9, the user's pick: option A of
// docs/design-system/m33/live-card.html): under Cores, in the meters' three columns, "Output",
// the last line it printed and how long ago, counting up once a second. A fresh line has a
// cursor blinking after it; a quiet one dims, unless the card's foot says its quiet is fine
// (a calm verdict, M33.13). A boosted job not short of CPU (its tasks rarely wait for a core,
// lib/output.ts) says so above it, so a low figure is not read as a boost doing nothing (M16.14);
// one whose boost misses some of its containers says how many instead.

import { Zap } from "lucide-react";

import { coresText } from "../../lib/doing";
import { isCalm } from "../../lib/looks";
import { boostedLittle, freeCores, outputView, reachText, usingText } from "../../lib/output";
import { progressView } from "../../lib/progress";
import type { Job } from "../../lib/types";
import { useMachines, useNodeNow } from "../../state/live";
import { cx } from "../../ui/cx";
import { useLooks } from "./LooksLine";

export function OutputRow({ job, cores }: { job: Job; cores: number | null | undefined }) {
  const now = useNodeNow();  // the node's clock, never this machine's
  const machine = (useMachines()?.machines ?? []).find((m) => m.name === job.worker);
  const calm = isCalm(useLooks(job));
  const doing = job.doing;
  if (!doing || progressView(doing.progress, doing.stage)) return null;
  const view = outputView(doing, now, calm);
  const reach = reachText(job.boost, doing);
  const little = !reach && boostedLittle(job.boost, doing.cpu_waiting_pct, freeCores(cores, machine?.cpu_pct),
                                         cores, doing.cpu_pct);
  return (
    <>
      {reach && (
        <p className="progress-src text-sm text-ink-2">
          <Zap aria-hidden className="mt-hair size-icon-s" />
          <span className="min-w-0 break-words">{reach}</span>
        </p>
      )}
      {little && (
        <p className="progress-src text-sm text-ink-2">
          <Zap aria-hidden className="mt-hair size-icon-s" />
          <span className="min-w-0 break-words"><b className="font-semibold text-ink-1">Boosted, using what it asks</b>{" "}
            <span className="num">{coresText(doing.cpu_pct)} of {cores} cores</span>, {usingText(little)}</span>
        </p>
      )}
      {view && (
        <p className="output-row" aria-label={`Output ${view.ago}: ${view.line}`}>
          <span aria-hidden>Output</span>
          <span aria-hidden className={cx("output-last", view.old && "old")}>
            <code>{view.line}</code>{view.fresh && <i className="output-cursor" />}
          </span>
          <span aria-hidden className={cx("output-ago num", view.old && "old")}>{view.ago}</span>
        </p>
      )}
    </>
  );
}
