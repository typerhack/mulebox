// A running job's card: its state as an icon, name, branch and id, where it came from, what
// it is doing, the time so far beside the usual, the cores the job alone uses, how far it is
// (ProgressRow.tsx) or, with no bar, its last output (OutputRow.tsx), what it downloads while it does, and, across its foot, what it looks like
// when it is not working. A card whose job just ended (EndedCard.tsx) is drawn by the same code,
// with `end`: its icon closes to the result and its facts say it (EndBits.tsx).

import { Bed, CircleDashed, Pause, Repeat, Timer } from "lucide-react";

import { duration, stateOf, stateText } from "../../lib/format";
import { heldWords } from "../../lib/health";
import { isHold } from "../../lib/hold";
import { coresText, doingWord } from "../../lib/doing";
import { waitReason } from "../../lib/lanes";
import { placeBits } from "../../lib/orderPlace";
import { pausedBy, pausesOf } from "../../lib/pauses";
import type { Job } from "../../lib/types";
import { useHeard, useMachines, useQueue } from "../../state/live";
import { openNotices } from "../../state/notices";
import { WithCode } from "../../ui/Code";
import { CopyText } from "../../ui/Copy";
import { Meter } from "../../ui/Meter";
import { cx } from "../../ui/cx";
import { Status } from "../../ui/Status";
import { EndMark, EndWords, type EndView } from "./EndBits";
import { Branch, Elapsed, JobId, JobName, Marks, OfUsual, QuestionMark, Source } from "./JobBits";
import { ScopeMark } from "./ScopeBits";
import { DownloadMeter } from "./DownloadMeter";
import { DragHandle, useDrag } from "./DragOrder";
import { HoldRow } from "./HoldBits";
import { JobMenu, MoveButtons } from "./JobMenu";
import { LooksLine } from "./LooksLine";
import { OutputRow } from "./OutputRow";
import { ProgressRow } from "./ProgressRow";
import { StartCell, StartReasons } from "./StartBits";
import { UpgradeSteps } from "./UpgradeSteps";

interface CardProps { job: Job; cores: number | null | undefined; total: number; end?: EndView }

export function JobCard({ job, cores, total, end }: CardProps) {
  const state = stateOf(job);
  const frozen = Boolean(job.paused);
  const pct = job.doing?.cpu_pct;
  const word = doingWord(job.doing);
  const upgrade = job.kind === "upgrade";  // its steps say what it does; its cores are not a job's
  const unheard = useHeard() !== null && upgrade;  // as last heard while not connected (M32.5)
  return (
    <article className="on-card job-card flex min-w-0 flex-wrap items-start gap-3 rounded-m border border-line bg-surface-2 p-3">
      {end ? <EndMark end={end} /> : (
        <Status state={state} word={frozen ? `${stateText(state)}, frozen` : unheard ? `${stateText(state)}, when last heard` : undefined}
          iconOnly still={frozen || unheard}
          size="l" className="mt-px" />
      )}
      <div className="job-body grid min-w-0 flex-1 gap-1">
        <span className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1"><JobName job={job} /><ScopeMark job={job} /></span>
        <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1"><Branch name={job.branch} /><JobId job={job} /></span>
        <span className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2">
          <Source job={job} />
          {end?.phase === "told" ? <EndWords job={job} state={end.state} /> : <>
            {job.doing && !upgrade && <CopyText text={word} title={job.kind === "runner" ? "GitHub step" : "Stage"} />}
            <OfUsual job={job} />
          </>}
        </span>
        {job.doing && !upgrade && (typeof pct === "number" && cores ? (
          <Meter name="Cores" value={(pct / cores)} text={coresText(pct)}
            label={`Cores this job uses: ${coresText(pct)} of ${cores}`} />
        ) : <p className="num text-sm text-ink-2">Cores: {coresText(pct)}</p>)}
        <ProgressRow doing={job.doing} />
        {!upgrade && <OutputRow job={job} cores={cores} />}
        <DownloadMeter download={job.doing?.download} trails={job.kind === "runner"} />
        {upgrade && <UpgradeSteps job={job} />}
        <QuestionMark job={job} />
      </div>
      <div className="flex flex-none items-center gap-2"><Marks job={job} /><JobMenu job={job} total={total} /></div>
      <LooksLine job={job} />
    </article>
  );
}

// A job a pause holds back gives the coordinator's whole sentence, who, why and until when,
// after the pause mark in ink (option B's waiting rows, docs/design-system/pauses/).
const Reason = ({ text, paused }: { text: string; paused?: boolean }) => (
  <span className="basis-full text-sm text-ink-2">
    {paused && (
      <span role="img" aria-label="Paused" className="mr-1 inline-block align-text-bottom text-ink-1">
        <Pause aria-hidden className="status-icon size-icon-s" />
      </span>
    )}
    <WithCode text={text} codeClassName="text-xs text-ink-1" />
  </span>
);

// Why a row stands where it does under the order rules, each reason with its rule's icon; the
// server's own full sentence is its tooltip and is on the job's page. It wraps inside the job's
// column, so the arrows keep their place.
function Place({ job }: { job: Job }) {
  // "runs beside others" only where it can: a machine the job may run on has a quick place.
  const on = job.can_run_on;
  const beside = (useMachines()?.machines ?? []).some((machine) => machine.quick_place != null && (!on || on.includes(machine.name)));
  const bits = placeBits(job, undefined, beside);
  if (!bits.length) return null;
  return (
    <span title={job.place_reason ?? undefined} className="place flex basis-full flex-wrap gap-x-3 text-sm text-ink-2">
      {bits.map(({ Icon, text }) => (
        <span key={text} className="flex min-w-0 items-start gap-1">
          <Icon aria-hidden className="mt-hair size-icon-s flex-none" /><span className="min-w-0 break-words">{text}</span>
        </span>
      ))}
    </span>
  );
}

// How long a waiting job usually runs, from its past passed runs: the figure the line is ordered
// by hand with, so it is in ink; a job with no such run says so, never a zero. A usual of no
// seconds is history too: "under 1s".
const Usual = ({ job }: { job: Job }) => (typeof job.usual_s === "number" ? (
  <span title="How long it usually runs, from its passed runs" className="inline-flex items-center gap-1">
    <Timer aria-hidden className="wait-fold size-icon-s" /><span className="wait-fold">usually </span><b className="num font-semibold text-ink-1">{job.usual_s < 1 ? "under 1s" : duration(job.usual_s)}</b>
  </span>
) : (
  <span title="No passed run of this job yet" className="inline-flex items-center gap-1">
    <CircleDashed aria-hidden className="wait-fold size-icon-s" /><span className="wait-fold">no usual yet</span><span aria-hidden className="wait-col">none yet</span>
  </span>
));

// A waiting row: its real queue position, the job, why it waits, why it stands there, when it
// starts (StartBits.tsx), how long it usually runs and how long it has waited, the four move arrows as one group, and the three dots.
// A job a node's checks hold back says so in four words, leading to the notices, which have the
// node's sentence and fix (the user's pick, option B of design-system/resting/).
function Held({ job }: { job: Job }) {
  const words = heldWords(job, useMachines()?.machines ?? []);
  if (!words) return null;
  return (
    <a href="#notices" onClick={openNotices} className="inline-flex basis-full items-center gap-1 text-sm font-medium">
      <Bed aria-hidden className="status-icon size-icon-s text-danger" /><span>{words}</span>
    </a>
  );
}

// Put back in line once, as its node could not set it up (coordinator/health.py).
const BackInLine = ({ job }: { job: Job }) => (job.retries ? (
  <span title="Its node could not set it up, so it went back in line. This happens once."
    className="inline-flex items-center gap-1 text-sm text-ink-2"><Repeat aria-hidden className="size-icon-s" />back in line once</span>
) : null);

export function WaitRow({ job, total, machineCount }: { job: Job; total: number; machineCount: number | null }) {
  const pauses = pausesOf(useQueue());
  const drag = useDrag();
  if (isHold(job)) return <HoldRow job={job} total={total} />;
  const held = Boolean(job.held_by?.length);
  const reason = held ? null : waitReason(job, machineCount);
  const paused = Boolean(pausedBy(job, pauses));
  const lifted = drag?.held?.id === job.job_id;
  return (
    <li className={cx("wait-row min-w-0 border-b border-line py-2", lifted && "wait-held", drag?.busy === job.job_id && "opacity-60")}>
      <span className="inline-flex items-center gap-1">
        <DragHandle job={job} />
        {job.position
          ? <span aria-label={`Position ${job.position}`} className="num min-w-4 text-right font-mono text-sm text-ink-2">{job.position}</span>
          : <Status state={stateOf(job)} iconOnly />}
      </span>
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-3">
        <JobName job={job} /><ScopeMark job={job} /><Branch name={job.branch} /><Source job={job} className="text-sm text-ink-2" />
        <BackInLine job={job} />
        {held && <Held job={job} />}
        {reason && <Reason text={reason} paused={paused} />}
        <StartReasons job={job} />
        <Place job={job} />
        <QuestionMark job={job} />
      </div>
      <div className="wait-side">
        <StartCell job={job} />
        <span className="wait-fig wait-usual gap-2 text-sm text-ink-2"><Usual job={job} /><Marks job={job} /></span>
        <span className="wait-time wait-fig text-sm text-ink-2"><span className="wait-fold">waiting</span> <Elapsed job={job} /></span>
        <span className="wait-ctl"><MoveButtons job={job} total={total} /><JobMenu job={job} total={total} /></span>
      </div>
    </li>
  );
}
