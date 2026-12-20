// The sending line of a waiting row whose files are still arriving through the relay (M27.21,
// the owner's pick: option A of design-system/m27/transfer-progress.html): under the job's name,
// where a row says why it waits, "Sending", a thin meter, the bytes of the whole, the speed and
// the time left. Stalled or dropped, the meter and its icon turn amber and the line leads with
// how long no byte came; once all has arrived it says "Sent" until the job takes its place.

import { Check, RotateCw, TriangleAlert } from "lucide-react";

import { sendingOf, type TransferView } from "../../lib/transfer";
import type { Job } from "../../lib/types";
import { MeterBar } from "../../ui/Meter";

export function TransferMeter({ view, big }: { view: TransferView; big?: boolean }) {
  const label = `${view.amount} ${view.up ? "arrived" : "fetched"}`;
  if (view.share === null) {
    return <span role="img" aria-label={label} title="The whole size is not known" className={big ? "track-open send-meter-big" : "track-open send-meter"} />;
  }
  const quiet = view.phase === "stalled" || view.phase === "dropped";
  return <MeterBar value={view.share} flat level={quiet ? "warn" : null} label={label}
    className={big ? "send-meter-big" : "send-meter"} />;
}

export const Resumed = ({ view }: { view: TransferView }) => (view.resumes ? (
  <span className="inline-flex items-center gap-1">
    <RotateCw aria-hidden className="size-icon-s" />{view.resumes === 1 ? "resumed after a drop" : `resumed ${view.resumes} times`}
  </span>
) : null);

export function SendLine({ job }: { job: Job }) {
  const view = sendingOf(job.transfer);
  if (!view) return null;
  if (view.phase === "done") {
    return (
      <span className="flex basis-full flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2">
        <span className="inline-flex items-center gap-1 font-semibold text-ink-1"><Check aria-hidden className="size-icon-s" />Sent</span>
        <span className="num">{view.amount.replace(/^.* of /, "")}</span><span>waiting for a slot</span>
      </span>
    );
  }
  const quiet = view.phase === "stalled" || view.phase === "dropped";
  return (
    <span className="flex basis-full flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2">
      <b className="inline-flex items-center gap-1 font-semibold text-ink-1">
        {quiet && <TriangleAlert aria-hidden className="status-icon size-icon-s text-warning" />}
        {view.phase === "dropped" ? "Connection dropped" : quiet ? `No bytes for ${view.quiet}` : view.word}
      </b>
      <TransferMeter view={view} />
      <span className="num font-medium text-ink-1">{view.amount}</span>
      {view.phase === "started" && <span>just started, speed not known yet</span>}
      {view.speed && <span className="num">{view.speed}</span>}
      {view.left && <span className="num">about {view.left} left</span>}
      {quiet && <span>goes on from there when {view.device} is back</span>}
      <Resumed view={view} />
    </span>
  );
}
