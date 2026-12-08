// How far a running GitHub job is, at the top of its Steps panel: the figure large with where it
// came from, and one plain tall bar of the whole job, always an estimate (soft, outlined). The
// steps themselves are the panel's list below, so they are not drawn twice
// (docs/design.md, Progress, CI runs; common/ci_progress.py).

import { progressView } from "../../lib/progress";
import type { Progress } from "../../lib/types";
import { MeterBar } from "../../ui/Meter";

export function CiProgress({ progress }: { progress: Progress | null | undefined }) {
  const view = progressView(progress);
  if (!view) return null;
  return (
    <section aria-label="Progress" className="grid gap-2 pb-3">
      <p className="progress-big"><b>{view.figure}</b><span className="text-ink-2">of the whole job; {view.source}</span></p>
      <MeterBar value={view.value} levels={false} flat estimate className="meter-tall"
        label={`Progress ${view.figure} of the whole job`} />
      <p className="max-w-read text-sm text-ink-2">
        An estimate from this job's steps. It never says 100% while the job runs.
      </p>
    </section>
  );
}
