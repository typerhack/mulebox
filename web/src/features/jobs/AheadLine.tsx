// A waiting job's download (docs/design.md, Downloads while a job waits in line): what it fetches
// before it gets a slot and how far that is, that it waits for its turn, or that it is ready.
// The words are the coordinator's (coordinator/ahead.py); the figures are the running card's own.

import { Download, PackageCheck, TriangleAlert } from "lucide-react";

import { downloadView } from "../../lib/download";
import { duration } from "../../lib/format";
import type { Job } from "../../lib/types";
import { MeterBar } from "../../ui/Meter";

// A project's own step whose tool prints no amount: that it goes on, and what it said last.
function SilentStep({ quiet, last }: { quiet?: number | null; last?: string | null }) {
  const when = typeof quiet === "number" && last ? `, last output ${quiet < 5 ? "now" : `${duration(quiet)} ago`}` : "";
  return (
    <>
      <span className="num">No amount given{when}</span>
      {last && <span title={last} className="min-w-0 basis-full truncate">{last}</span>}
    </>
  );
}

export function AheadLine({ job }: { job: Job }) {
  const ahead = job.ahead;
  if (!ahead) return null;
  if (ahead.state !== "downloading") {
    const Icon = ahead.state === "ready" ? PackageCheck : ahead.state === "failed" ? TriangleAlert : Download;
    return (
      <span className="flex min-w-0 basis-full items-start gap-1 text-sm text-ink-2">
        <Icon aria-hidden className={ahead.state === "failed" ? "status-icon mt-hair size-icon-s flex-none text-warning" : "mt-hair size-icon-s flex-none"} />
        <span className="min-w-0 break-words first-letter:uppercase">{ahead.text}</span>
      </span>
    );
  }
  const silent = ahead.download?.what === "step" ? ahead.download : null;
  const view = silent ? null : downloadView(ahead.download);
  const figures = view && [view.amount !== "size not known" && view.amount, view.quiet ?? (view.wholeNode ? null : view.speed)].filter(Boolean).join(", ");
  return (
    <span className="flex min-w-0 basis-full flex-wrap items-center gap-x-2 text-sm text-ink-2">
      <span className="flex min-w-0 items-start gap-1">
        <Download aria-hidden className="mt-hair size-icon-s flex-none text-ink-1" />
        <span className="min-w-0 wrap-anywhere"><b className="font-semibold text-ink-1">Downloading</b>{view?.subject ? ` ${view.subject}` : ""}, moves to a slot when ready</span>
      </span>
      {view && view.share !== null && <MeterBar value={view.share} level={view.quiet ? "warn" : null} className="meter-flat w-col-s flex-none" label={`Downloaded ${view.amount}`} />}
      {figures && <span className="num">{figures}</span>}
      {silent && <SilentStep quiet={silent.quiet_s} last={silent.last_line} />}
    </span>
  );
}
