// A waiting row's start (M16.13, the owner's pick: option A of
// docs/design-system/m16/start-estimate.html): a figure in its own column, first of the three, as
// it answers "when"; its end is the cell's tip. A start that is not known is the dashed circle and
// "not known", and the reason's line names who ahead has no usual time. One that waits for a job on
// its branch, or for one past its usual time, names it there too, "when free" standing as the figure
// while nobody knows when. A GitHub run likely to be
// cancelled is the one row that gets words and a button: the warning beside its start, the
// reason's line saying by how much, and Boost when a boost would help.

import { CircleDashed, TriangleAlert, Zap } from "lucide-react";
import { useState } from "react";

import { controlJob, problemText, tokenStore } from "../../lib/api";
import { choiceText, startView } from "../../lib/estimate";
import { useStore } from "../../lib/store";
import type { Job } from "../../lib/types";
import { useNodeNow, useQueue } from "../../state/live";
import { sayBoost } from "../../state/boost";
import { useDrag } from "./DragOrder";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";

function useStart(job: Job) {
  const now = useNodeNow();
  const queue = useQueue();
  const rows = queue ? [...queue.running, ...queue.queued] : [];
  return { view: startView(job.estimate, now, rows), now };
}

export function StartCell({ job }: { job: Job }) {
  const { view: was, now } = useStart(job);
  // While a row is held, the start it would have (DragOrder.tsx), and the one it has beside it.
  const preview = useDrag()?.preview?.[job.job_id];
  const queue = useQueue();
  const view = preview ? startView(preview, now, queue ? [...queue.running, ...queue.queued] : []) : was;
  const changed = Boolean(preview && was && view && view.figure !== was.figure);
  if (job.ahead?.state === "downloading" || job.ahead?.state === "waiting") {
    return <span title="It starts once its download is done and a slot is free" className="wait-fig text-sm text-ink-2"><span className="wait-fold">starts </span>when ready</span>;
  }
  if (!view) return <span className="wait-fig" />;  // an older node sends none
  if (view.figure === null) {
    return (
      <span title={view.unknown ? `Not known: ${view.unknown}` : "Not known"} className="wait-fig text-sm text-ink-2">
        <CircleDashed aria-hidden className="size-icon-s" /><span className="wait-fold">start </span>not known
      </span>
    );
  }
  return (
    <span title={view.freeing ? view.waits?.replace("starts", "Starts") : view.end ? `Starts in about ${view.figure}, ${view.end}` : undefined} className="wait-fig text-sm text-ink-2">
      {view.cancel && <TriangleAlert aria-label="Likely to be cancelled" className="status-icon size-icon-s text-warning" />}
      <span className="wait-fold">{view.paused || view.freeing ? "starts " : "starts in about "}</span>
      <b className={cx("num font-semibold", changed ? "text-accent" : "text-ink-1")}>{view.figure}</b>
      {changed && <s className="num text-ink-3">{was?.figure ?? "not known"}</s>}
    </span>
  );
}

// Under the name: who ahead makes the start unknown, and the warning with its way out.
export function StartReasons({ job }: { job: Job }) {
  const { view, now } = useStart(job);
  const token = useStore(tokenStore);
  const [problem, setProblem] = useState<string | null>(null);
  if (!view) return null;
  const boost = job.boost ? null : job.estimate?.choices?.find((c) => c.kind === "boost");
  const words = boost ? choiceText(boost, now) : null;
  const send = async () => {
    setProblem(null);
    try {
      sayBoost(job, await controlJob(job.job_id, "boost"));
    } catch (failure) {
      setProblem(`Not boosted. ${problemText(failure)}`);
    }
  };
  return (
    <>
      {view.figure === null && view.unknown && <span className="basis-full text-sm text-ink-2">{view.unknown}</span>}
      {view.waits && <span className="basis-full text-sm text-ink-2">{view.waits}</span>}
      {view.cancel && (
        <span className="flex basis-full flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <span className="inline-flex items-start gap-1">
            <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />
            <span>Likely to be cancelled: {view.cancel}</span>
          </span>
          {token && words && (
            <Button onClick={() => void send()}><Zap aria-hidden className="size-icon-s" />Boost: {words.gives}</Button>
          )}
          {problem && <span role="alert" className="font-medium">{problem}</span>}
        </span>
      )}
    </>
  );
}
