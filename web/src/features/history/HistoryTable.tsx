// History as a table (M33.14, design-system/m33/run-kinds.html, option A): Result, Kind, Job,
// Source, Tests, Ended, Took. The heads and every row are one grid: each row is a subgrid of the
// table's columns (styles/history.css), so a head stands over its cells whatever they hold. In a
// narrow box the heads go and a row folds as the mockup's phone does: result and end, the job
// with its source, the kind, then tests and time. A smart CI run whose answer the node proved
// skipped steps (coordinator/skip_proof.py) says under what it took about how long that saved
// (M34.8), from the full job's usual length.

import { dayTime, roughly, stateOf } from "../../lib/format";
import { provenSkip } from "../../lib/skipWhy";
import { testsView } from "../../lib/tests";
import type { Job } from "../../lib/types";
import { Status } from "../../ui/Status";
import { relatedEnd, scopeTip } from "../jobs/ScopeBits";
import { wordOf, why } from "../jobs/DoneList";
import { FileCount } from "../jobs/FilesBits";
import { Branch, Elapsed, JobId, JobName, RetiredMark, Source } from "../jobs/JobBits";
import { TestCount, TestsWhy } from "../jobs/TestsBits";
import { KindCell } from "./KindCell";

export const COLUMNS = ["Result", "Kind", "Job", "Source", "Tests", "Ended", "Took"];

// When it ended: the time alone today, else the day too ("yesterday 17:20", "3 Oct 09:41").
export function endedText(seconds: number | null | undefined, now: number): string {
  if (!seconds) return "-";
  const said = dayTime(seconds, now);
  return said.startsWith("today ") ? said.slice(6) : said;
}

export function SavedLine({ job }: { job: Job }) {
  const answer = provenSkip(job.smart);
  if (!answer?.usual_s) return null;
  return <span className="block" title="The full job's usual length when the node said yes">saved about {roughly(answer.usual_s)}</span>;
}

function Row({ job, now }: { job: Job; now: number }) {
  const reason = why(job), tests = testsView(job), end = relatedEnd(job);
  return (
    <li role="row" className="hist-row">
      <span role="cell" className="hist-result">
        <Status state={end?.state ?? stateOf(job)} word={end?.word ?? wordOf(job)} tip={end ? scopeTip(job) : undefined} />
      </span>
      <span role="cell" className="hist-kind"><KindCell job={job} /></span>
      <span role="cell" className="hist-job">
        <JobName job={job} className="break-words" /><RetiredMark on={job.retired} /><Branch name={job.kind === "hold" ? null : job.branch} />
        <JobId job={job} /><span className="hist-src-in"><Source job={job} className="text-sm text-ink-2" /></span><FileCount job={job} />
        {reason && <span className="basis-full text-sm break-words text-ink-2">{reason}</span>}
        <TestsWhy view={tests} />
      </span>
      <span role="cell" className="hist-src text-sm text-ink-2"><Source job={job} /></span>
      <span role="cell" className="hist-tests hist-fig"><TestCount view={tests} /></span>
      <span role="cell" className="hist-end hist-fig">{endedText(job.finished_at, now)}</span>
      <span role="cell" className="hist-took hist-fig"><Elapsed job={job} /><SavedLine job={job} /></span>
    </li>
  );
}

export function HistoryTable({ jobs, now = Date.now() / 1000 }: { jobs: Job[]; now?: number }) {
  return (
    <div className="hist-box">
      <ol role="table" aria-label="Finished jobs" className="hist">
        <li role="row" className="hist-row hist-heads">
          {COLUMNS.map((name) => <span key={name} role="columnheader">{name}</span>)}
        </li>
        {jobs.map((job) => <Row key={job.job_id} job={job} now={now} />)}
      </ol>
    </div>
  );
}
