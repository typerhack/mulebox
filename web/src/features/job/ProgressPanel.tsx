// How far a running job is, on its page (the owner's pick, docs/design-system/progress/): the
// figure large with where it came from, the stages as even steps, one plain tall bar of the
// whole job, the stage times on demand, and a line on what the bar is. Only while the job runs
// and something tells (coordinator/progress.py); the Stages panel keeps the waterfall.

import { Clock, ListChecks } from "lucide-react";

import { countView, currentStage, progressView, stepsOf } from "../../lib/progress";
import type { Job, JobDetail } from "../../lib/types";
import { MeterBar } from "../../ui/Meter";
import { Panel } from "../../ui/Panel";
import { useMedia } from "../../ui/useMedia";
import { StageSteps, StageTimes } from "./StageSteps";

const NARROW = "(max-width: 480px)";

function why(whole: boolean, exact: boolean, runs: number | null | undefined): string {
  if (whole) {
    const over = runs ? ` over ${runs} runs` : "";
    return `The bar is the whole job: the stages done and the current one's figure, at the usual length of each${over}, so it is an estimate. It never says 100% while the job runs.`;
  }
  if (exact) return "The bar is the runner's own count of its tests; the stages around them are not in it.";
  return "The bar is an estimate from the tests seen so far. It never says 100% while the job runs.";
}

export function ProgressPanel({ job, live, now }: { job: JobDetail; live: Job | null; now: number }) {
  const narrow = useMedia(NARROW, false);
  const doing = live?.doing ?? job.doing;
  const view = job.state === "finished" ? null : progressView(doing?.progress, doing?.stage);
  const rows = stepsOf(job, currentStage(job, doing?.progress?.stage ?? doing?.stage), now);
  const count = view || job.state === "finished" ? null : countView(doing?.progress);
  if (count) {
    return (
      <Panel title="Progress" label="Progress" icon={<ListChecks aria-hidden className="size-icon" />} strong
        note="counted, no total" bodyClassName="grid gap-3">
        <p className="progress-big"><b>{count.done === 1 ? "1 test" : `${count.done} tests`}</b><span className="text-ink-2">so far, by {count.runner}</span></p>
        {rows.length > 0 && (narrow ? <StageTimes rows={rows} /> : <StageSteps rows={rows} />)}
        <p className="max-w-read text-sm text-ink-2">No percentage: {count.runner} prints no total of its own, and this command has no earlier pass to measure against. Run it again after a pass and it gets one.</p>
      </Panel>
    );
  }
  if (!view) return null;
  const at = rows.findIndex((row) => row.state === "now");
  const where = at >= 0 ? `stage ${at + 1} of ${rows.length}, ` : "";
  const beside = `${view.whole ? "of the whole job; " : ""}${where}${view.source}`;
  return (
    <Panel title="Progress" label="Progress" icon={<ListChecks aria-hidden className="size-icon" />} strong
      note={view.exact ? "counted" : "an estimate"} bodyClassName="grid gap-3">
      <p className="progress-big"><b>{view.figure}</b><span className="text-ink-2">{beside}</span></p>
      <div className="grid gap-2">
        {rows.length > 0 && (narrow ? <StageTimes rows={rows} /> : <StageSteps rows={rows} />)}
        <MeterBar value={view.value} levels={false} flat estimate={!view.exact} className="meter-tall"
          label={`Progress ${view.figure}${view.whole ? " of the whole job" : ""}`} />
      </div>
      {rows.length > 0 && !narrow && (
        <details className="stage-times-box">
          <summary><Clock aria-hidden className="size-icon-s" />Stage times</summary>
          <StageTimes rows={rows} />
        </details>
      )}
      <p className="max-w-read text-sm text-ink-2">{why(view.whole, view.exact, job.usual?.runs)}</p>
    </Panel>
  );
}
