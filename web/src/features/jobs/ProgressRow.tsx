// A running job's progress on its card (the owner's pick, docs/design-system/progress/): one
// plain bar to the whole job's figure, solid when the runner counted it and soft with an
// outline when it is an estimate, and under it where the figure came from, in words. Tests
// counted with nothing to measure them against get the count in words alone, with no bar.

import { Layers, ListChecks } from "lucide-react";

import { countView, progressView } from "../../lib/progress";
import type { Doing } from "../../lib/types";
import { Meter } from "../../ui/Meter";

export function ProgressRow({ doing }: { doing: Doing | null | undefined }) {
  const view = progressView(doing?.progress, doing?.stage);
  const count = view ? null : countView(doing?.progress);
  if (count) {
    return (
      <p className="progress-src text-sm text-ink-2" aria-label={`Progress: ${count.line}`}>
        <ListChecks aria-hidden className="mt-hair size-icon-s" /><span className="min-w-0 break-words">{count.line}</span>
      </p>
    );
  }
  if (!view) return null;
  const Icon = view.byStage ? Layers : ListChecks;
  return (
    <>
      <Meter name="Progress" value={view.value} text={view.figure} levels={false} flat estimate={!view.exact}
        label={`Progress ${view.figure}${view.whole ? " of the whole job" : ""}: ${view.source}`} />
      <p className="progress-src text-sm text-ink-2">
        <Icon aria-hidden className="mt-hair size-icon-s" /><span className="min-w-0 break-words">{view.source}</span>
      </p>
    </>
  );
}
