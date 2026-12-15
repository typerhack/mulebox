// A running card with no progress bar says the job is alive (M33.9, the user's pick: option A of
// docs/design-system/m33/live-card.html): under Cores, in the meters' three columns, "Output",
// the last line it printed and how long ago, counting up once a second. A fresh line has a
// cursor blinking after it; a quiet one dims. A boosted job using little while its node has
// cores free says so above it, so a low figure is not read as a boost doing nothing (M16.14).

import { Zap } from "lucide-react";

import { coresText } from "../../lib/doing";
import { boostedLittle, freeCores, outputView } from "../../lib/output";
import { progressView } from "../../lib/progress";
import type { Job } from "../../lib/types";
import { useAge, useMachines, useQueue } from "../../state/live";
import { cx } from "../../ui/cx";

export function OutputRow({ job, cores }: { job: Job; cores: number | null | undefined }) {
  // The node's time now, from the snapshot's and the seconds since it came, so a dev machine's
  // clock that runs ahead or behind never ages a fresh line.
  const age = useAge();
  const sent = useQueue()?.now;
  const machine = (useMachines()?.machines ?? []).find((m) => m.name === job.worker);
  const doing = job.doing;
  if (!doing || progressView(doing.progress, doing.stage)) return null;
  const view = outputView(doing, typeof sent === "number" ? sent + age : Date.now() / 1000);
  const little = boostedLittle(job.boost, freeCores(cores, machine?.cpu_pct));
  return (
    <>
      {little && (
        <p className="progress-src text-sm text-ink-2">
          <Zap aria-hidden className="mt-hair size-icon-s" />
          <span className="min-w-0 break-words"><b className="font-semibold text-ink-1">Boosted, using what it asks</b>{" "}
            <span className="num">{coresText(doing.cpu_pct)} of {cores} cores</span>, with cores free beside it</span>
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
