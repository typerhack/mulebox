// A running job's card: its state as an icon, name, branch and id, where it came from, what
// it is doing, the time so far beside the usual, the cores the job alone uses, how far it is
// (ProgressRow.tsx) or, with no bar, its last output (OutputRow.tsx), what it downloads while it does,
// for a GitHub run that the node's answer let skip its tests (SkipLine.tsx), and, across its foot, what it looks like
// when it is not working. A card whose job just ended (EndedCard.tsx) is drawn by the same code,
// with `end`: its icon closes to the result and its facts say it (EndBits.tsx).


import { stateOf, stateText } from "../../lib/format";
import { coresText, doingWord } from "../../lib/doing";
import { isPartly } from "../../lib/unseen";
import type { Job } from "../../lib/types";
import { useHeard } from "../../state/live";
import { CopyText } from "../../ui/Copy";
import { Meter } from "../../ui/Meter";
import { Status } from "../../ui/Status";
import { WhereLine } from "../placement/WhereLine";
import { EndMark, EndWords, type EndView } from "./EndBits";
import { Branch, JobId, JobName, Marks, OfUsual, QuestionMark, Source } from "./JobBits";
import { ScopeMark } from "./ScopeBits";
import { SkipLine } from "./SkipLine";
import { DownloadMeter } from "./DownloadMeter";
import { JobMenu } from "./JobMenu";
import { LightLine } from "./LightLine";
import { LooksLine } from "./LooksLine";
import { UnseenLine } from "./UnseenLine";
import { OutputRow } from "./OutputRow";
import { ProgressRow } from "./ProgressRow";
import { UpgradeSteps } from "./UpgradeSteps";

interface CardProps { job: Job; cores: number | null | undefined; total: number; end?: EndView }

export function JobCard({ job, cores, total, end }: CardProps) {
  const state = stateOf(job);
  const frozen = Boolean(job.paused);
  const pct = job.doing?.cpu_pct;
  const partly = isPartly(job.doing?.unseen);  // Docker works for it out of sight: a build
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
          <Source job={job} iconOnly={Boolean(job.via_relay)} />
          {end?.phase === "told" ? <EndWords job={job} state={end.state} /> : <>
            {job.doing && !upgrade && <CopyText text={word} title={job.kind === "runner" ? "GitHub step" : "Stage"} />}
            <OfUsual job={job} />
          </>}
        </span>
        <WhereLine job={job} />
        <SkipLine job={job} />
        {job.doing && !upgrade && (typeof pct === "number" && cores ? (
          <Meter name="Cores" value={(pct / cores)} text={partly ? `${coresText(pct)} or more` : coresText(pct)} partial={partly}
            label={`Cores this job uses: ${coresText(pct)}${partly ? " or more" : ""} of ${cores}`} />
        ) : <p className="num text-sm text-ink-2">Cores: {coresText(pct)}</p>)}
        {!upgrade && <UnseenLine unseen={job.doing?.unseen} cores={pct} />}
        <LightLine job={job} />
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
