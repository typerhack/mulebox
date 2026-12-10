// The foot of an upgrade card while the page cannot hear the coordinator (M32.5; option A of
// docs/design-system/upgrade-row-mockup.html, states 3 and 7): first a restart, said as one, with
// the time last heard; past a restart's usual length many times over, how long there has been no
// word, and Try now. Nothing about how the upgrade went: the page does not know.

import { OctagonAlert, RotateCw } from "lucide-react";

import { clockSeconds, duration, roughly } from "../../lib/format";
import { gapOf } from "../../lib/restart";
import type { Job } from "../../lib/types";
import { checkHealth, reconnectNow, useAge, useHeard, useMachines } from "../../state/live";
import { Button } from "../../ui/Button";

export function UpgradeGap({ job }: { job: Job }) {
  useAge();  // the silence's length counts up with the clock
  const heard = useHeard(), machines = useMachines();
  const host = machines?.machines.find((machine) => machine.host)?.name ?? null;
  const gap = gapOf(job, heard, host, Date.now() / 1000);
  if (!gap) return null;
  const at = clockSeconds(gap.heard);
  if (gap.kind === "restarting") {
    return (
      <div role="status" className="flex items-start gap-2 border-t border-line pt-2">
        <RotateCw aria-hidden className="status-icon mt-hair size-icon flex-none text-ink-1" />
        <p className="text-sm text-ink-1"><strong className="font-semibold">Restarting mulebox.</strong> This page reconnects by itself.{" "}
          <span className="text-ink-2">Last heard at <span className="num">{at}</span>; the steps are as they were then.</span></p>
      </div>
    );
  }
  const tryNow = () => { reconnectNow(); void checkHealth(); };
  return (
    <div role="status" className="flex flex-wrap items-start gap-2 border-t border-line pt-2">
      <OctagonAlert aria-hidden className="status-icon mt-hair size-icon flex-none text-danger" />
      <p className="min-w-0 flex-1 basis-col-l text-sm text-ink-1">
        <strong className="font-semibold">No word from {gap.node} for <span className="num">{duration(gap.quiet_s)}</span>.</strong>
        {gap.restart_s ? <> Its restart usually takes about {roughly(gap.restart_s)}.</> : null}{" "}
        <span className="text-ink-2">How the upgrade went is not known; this is what the page last heard, at <span className="num">{at}</span>.</span>
      </p>
      <Button onClick={tryNow}><RotateCw aria-hidden className="size-icon" />Try now</Button>
    </div>
  );
}
