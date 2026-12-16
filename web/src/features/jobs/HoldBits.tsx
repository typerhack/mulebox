// A person's hold on a node (docs/design-system/holds/, option A, the user's pick): while it
// waits, a row in the line with the coordinator's sentence and the same move arrows as a job;
// once it has the node, a card where the running jobs sit, with who holds it, how much, the
// time used of its limit and the time left. Release is in its three dots and asks once more.
// A hold is someone's choice, not a fault: its hand is drawn in ink, like frozen and paused.

import { Timer, TriangleAlert } from "lucide-react";

import { clockTime, timeLeft } from "../../lib/format";
import { forText, holdIcon, holdNode, holdNote, holdTime, holdWhat, holder, quietText } from "../../lib/hold";
import type { Job } from "../../lib/types";
import { useAge } from "../../state/live";
import { WithCode } from "../../ui/Code";
import { MeterBar } from "../../ui/Meter";
import { Tip } from "../../ui/Tip";
import { Elapsed, JobId } from "./JobBits";

// Who holds it, as an icon: the agent's when an agent asked, else a person's hand (lib/hold.ts).
function HoldIcon({ job, className }: { job: Job; className: string }) {
  const Icon = holdIcon(job);
  return <Icon aria-hidden className={className} />;
}
import { JobMenu, MoveButtons } from "./JobMenu";
import { KindMark } from "./KindBits";

const FACTS = "flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2";

function Quiet({ text }: { text: string }) {
  return (
    <p role="status" className="flex items-start gap-2 text-sm">
      <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" /><span className="min-w-0">{text}</span>
    </p>
  );
}

export function HoldCard({ job, total }: { job: Job; total: number }) {
  const age = useAge();
  const time = holdTime(job, (job.elapsed_s ?? 0) + age), quiet = quietText(job, age);
  const until = job.hold?.until;
  return (
    <article aria-label={`${holdNode(job)} held by ${holder(job)}`}
      className="on-card flex min-w-0 flex-wrap items-start gap-3 rounded-m border border-line bg-surface-2 p-3">
      <Tip text="Held">
        <span role="img" aria-label="Held" className="mt-px inline-grid place-items-center text-ink-1">
          <HoldIcon job={job} className="status-icon size-icon-m" />
        </span>
      </Tip>
      <div className="grid min-w-0 flex-1 gap-1">
        <b className="font-semibold">Held by {holder(job)}</b>
        <span className={FACTS}><span>{holdWhat(job)}</span><JobId job={job} /></span>
        <span className={FACTS}>
          {job.started_at ? <span className="num whitespace-nowrap">since {clockTime(job.started_at)}</span> : null}
          {until ? <span className="num whitespace-nowrap">until {clockTime(until)} at most</span> : null}
        </span>
        {time && (
          <div className="meter-row">
            <span className="truncate text-sm text-ink-2">Time</span>
            <MeterBar className="meter-flat" value={time.used} level={quiet ? "warn" : null}
              label={`Time used of the hold's limit: ${timeLeft(time.left)}`} />
            <span className="num text-sm font-medium">{timeLeft(time.left)}</span>
          </div>
        )}
        {quiet ? <Quiet text={quiet} /> : <p className="text-sm text-ink-2">{holdNote(job)}</p>}
      </div>
      <div className="flex flex-none items-center gap-2"><JobMenu job={job} total={total} /></div>
    </article>
  );
}

// The hold while it waits its turn: position, a hand, who it is for, how much it takes and for
// how long, then the coordinator's own sentence on when its turn comes.
export function HoldRow({ job, total }: { job: Job; total: number }) {
  const age = useAge();
  const limit = forText(job.hold?.for_s), quiet = quietText(job, age);
  return (
    <li className="wait-row min-w-0 border-b border-line py-2">
      <span aria-label={`Position ${job.position ?? "-"}`} className="num min-w-4 text-right font-mono text-sm text-ink-2">{job.position ?? "-"}</span>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <span className="inline-flex min-w-0 items-center gap-2">
          <HoldIcon job={job} className="status-icon size-icon-s flex-none text-ink-1" /><b className="font-semibold">Hold for {holder(job)}</b>
        </span>
        <span className="text-sm whitespace-nowrap text-ink-2">{holdWhat(job)}</span>
        {limit && (
          <span className="inline-flex items-center gap-1 text-sm whitespace-nowrap text-ink-2">
            <Timer aria-hidden className="size-icon-s" />for {limit} at most
          </span>
        )}
        {job.waiting_for && <span className="basis-full text-sm text-ink-2"><WithCode text={job.waiting_for} codeClassName="text-xs text-ink-1" /></span>}
        {quiet && <span className="basis-full"><Quiet text={quiet} /></span>}
      </div>
      <div className="wait-side">
        <span className="wait-kind"><KindMark job={job} /></span><span /><span />
        <span className="wait-time wait-fig text-sm text-ink-2"><span className="wait-fold">waiting</span> <Elapsed job={job} /></span>
        <span className="wait-ctl"><MoveButtons job={job} total={total} /><JobMenu job={job} total={total} /></span>
      </div>
    </li>
  );
}
