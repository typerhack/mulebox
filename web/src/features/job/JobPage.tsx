// One job's page: how it went, its controls, how far it is while it runs, its stages beside its
// live log, and its details.
// A GitHub job's page says GitHub has its output and shows its steps (CiSteps.tsx).

import { ArrowLeft, ExternalLink, Server } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { tokenStore } from "../../lib/api";
import { away } from "../../lib/away";
import { WAITING, branchOf, clock, isCI, nameParts, repository, safeUrl, stateOf } from "../../lib/format";
import { quietText } from "../../lib/quiet";
import { useStore } from "../../lib/store";
import type { JobDetail } from "../../lib/types";
import { testsView } from "../../lib/tests";
import { tickStore, useMachines, useQueue } from "../../state/live";
import { LinkButton } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Status } from "../../ui/Status";
import { Branch, JobId, Marks, RetiredMark, Source } from "../jobs/JobBits";
import { relatedEnd } from "../jobs/ScopeBits";
import { WhereLine } from "../placement/WhereLine";
import { KindLine } from "./KindLine";
import { CiSteps } from "./CiSteps";
import { FilesPanel } from "./FilesPanel";
import { CancelControl, SteerButtons, cancellable, said, steers } from "./JobControls";
import { AloneNote, GoingBack, JobFacts, resultText } from "./JobParts";
import { LOG_ID, LogPanel } from "./LogPanel";
import { clearSummaries, underlineSummaries } from "./logMarks";
import { LooksNote } from "./LooksNote";
import { ProgressPanel } from "./ProgressPanel";
import { RoutePanel } from "./RoutePanel";
import { StartPanel } from "./StartPanel";
import { TestsNote } from "./TestsNote";
import { TestsPanel } from "./TestsPanel";
import { useJob } from "./useJob";
import { useRunUsage } from "./useRunUsage";
import { RunTimePanel, StagesPanel } from "./Waterfall";

const Crumb = () => (
  <a href="#/" className="inline-flex min-h-ctl-s touch:min-h-ctl-touch items-center gap-2 justify-self-start font-medium text-ink-2 no-underline hover:text-ink-1">
    <ArrowLeft aria-hidden className="size-icon" />Back to the queue
  </a>
);

function Loaded({ job, first, finish, merge }: { job: JobDetail; first: JobDetail; finish: (j: JobDetail) => void; merge: (p: Partial<JobDetail>) => void }) {
  const token = useStore(tokenStore);
  const snapshot = useQueue(), machines = useMachines();
  useStore(tickStore);
  const [state, setState] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [goBack, setGoBack] = useState(false);
  const now = Date.now() / 1000;
  const ci = isCI(job);
  const live = [...(snapshot?.running ?? []), ...(snapshot?.queued ?? [])].find((row) => row.job_id === job.job_id) ?? null;
  const shownJob: JobDetail = { ...job, question: job.state === "finished" ? null : live?.question ?? job.question };
  const node = machines?.machines.find((m) => m.name === job.worker);
  const cores = node?.cores, used = useRunUsage(job);
  const shown = job.state === "finished" ? stateOf(job) : state ?? stateOf(job);
  const end = relatedEnd(job);  // a related run's own ending (M33.12)
  const [project, name] = nameParts(job);
  const run = safeUrl(job.run_url);
  const result = resultText(job), line = problem ?? said(job);
  const onEnd = useCallback((final: JobDetail, atEnd: boolean) => {
    finish(final);
    // The whole log is on the page now: underline the runners' own summary lines in it.
    const tests = testsView(final);
    if (tests?.counted) underlineSummaries(document.getElementById(LOG_ID), tests.summaries, tests.tone === "failed");
    // Only for a job watched to its end, and never while its log is being read further up.
    if (first.state !== "finished" && atEnd) setGoBack(true);
  }, [finish, first.state]);

  useEffect(() => clearSummaries, []);

  return (
    <div className="@container grid min-w-0 gap-gap">
      <Crumb />
      <header className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="flex max-w-full flex-auto flex-wrap items-center gap-x-3 gap-y-1">
          <Status state={end?.state ?? shown} word={end?.word} size="xl" still={Boolean(job.paused)} className="text-lg font-semibold" />
          <h1 className="text-xl leading-tight font-semibold tracking-tight">
            {ci && "CI "}{project}{name && <> <span className="font-normal text-ink-3">/</span> {name}</>}
          </h1>
          <RetiredMark on={job.project_retired} />
          {job.state !== "finished" && <Marks job={job} words />}
          <KindLine job={job} />
        </div>
        {token && (
          <div role="group" aria-label="Job controls" className="flex min-w-0 flex-wrap gap-2">
            {steers(job) && <SteerButtons job={job} onChange={merge} onProblem={setProblem} />}
            {run && (
              <LinkButton href={run} target="_blank" rel="noopener noreferrer">
                <ExternalLink aria-hidden className="size-icon-s" />{job.state === "finished" ? "Open the GitHub run" : "Follow it live on GitHub"}
              </LinkButton>
            )}
            {cancellable(job) && <CancelControl job={job} />}
          </div>
        )}
        {!token && away() && job.may_cancel && !job.cancel_requested && <CancelControl job={job} />}
        {!token && run && <LinkButton href={run} target="_blank" rel="noopener noreferrer"><ExternalLink aria-hidden className="size-icon-s" />Open the GitHub run</LinkButton>}
        {line && steers(job) && <p role="status" className="basis-full text-sm text-ink-2">{line}</p>}
        {result && <p role="status" className="basis-full text-sm text-ink-2">{result}</p>}
        {job.place_reason && WAITING.has(job.state) && <p className="basis-full text-sm text-ink-2">Its place in line: {job.place_reason}.</p>}
        <WhereLine job={{ ...job, pick: live ? live.pick : job.pick }} className="basis-full" />
        <p className="flex basis-full flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-2">
          <Branch name={branchOf(job)} /><JobId job={job} /><Source job={job} />
          {job.worker && <span className="inline-flex items-center gap-1 whitespace-nowrap"><Server aria-hidden className="size-icon-s" />{job.worker}</span>}
          <span className="num">{job.started_at ? `started ${clock(job.started_at)}` : `created ${clock(job.created_at)}`}</span>
        </p>
      </header>
      {goBack && <GoingBack onStay={() => setGoBack(false)} />}
      <AloneNote job={shownJob} />
      <LooksNote job={{ ...job, looks: live ? live.looks : job.looks, doing: live?.doing ?? job.doing }} />
      <TestsNote job={job} />
      <RoutePanel job={job} />
      <StartPanel job={job} live={live} />
      {ci && (
        <p className="max-w-read text-sm text-ink-2">
          GitHub Actions runs this job of {repository(job)} on this machine and holds one of its build slots while it
          does. The steps below show about how far it is while it runs, each step as it starts, and a step's output once
          the runner writes it, often only when the step ends. GitHub has it second by second, and the result.
        </p>
      )}
      {!ci && <ProgressPanel job={job} live={live} now={now} />}
      <div className="job-split">
        <div className="grid min-w-0 content-start gap-gap">
          {ci ? <RunTimePanel job={job} live={live} cores={cores} now={now} used={used} version={node?.version} />
              : <StagesPanel job={job} live={live} cores={cores} now={now} used={used} version={node?.version} />}
          <TestsPanel job={job} now={now} />
          <FilesPanel job={job} now={now} />
        </div>
        {ci ? <CiSteps job={job} now={now} progress={(live?.doing ?? job.doing)?.progress} onState={setState} onEnd={onEnd} />
            : <LogPanel jobId={job.job_id} quiet={job.state === "finished" ? "" : quietText(job.activity)} onState={setState} onEnd={onEnd} />}
      </div>
      <JobFacts job={job} />
    </div>
  );
}

export function JobPage({ jobId, onUnknown }: { jobId: string; onUnknown?: () => void }) {
  const { job, first, error, unknown, finish, merge } = useJob(jobId);
  useEffect(() => { if (unknown) onUnknown?.(); }, [unknown]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (error) {
    return <div className="grid gap-gap"><Crumb /><Panel title="Job" label="Job" strong><p>Could not load this job: {error}</p></Panel></div>;
  }
  if (!job || !first) {
    return <div className="grid gap-gap"><Crumb /><p role="status" className="text-ink-2">Loading</p></div>;
  }
  return <Loaded key={jobId} job={job} first={first} finish={finish} merge={merge} />;
}
