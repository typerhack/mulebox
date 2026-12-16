// Finished jobs as rows: the state with its mark and word, the job, where a GitHub job failed
// or what its test count did to it, then the files it kept and the tests it ran, the machine or the time it finished,
// and how long it ran. Used by the Failed, Passed
// and Recent tabs and by the History page.

import { FAILED, branchOf, clock, stateOf } from "../../lib/format";
import { testsView } from "../../lib/tests";
import type { Job } from "../../lib/types";
import { Status } from "../../ui/Status";
import { Branch, Elapsed, JobId, JobName, RetiredMark, Source } from "./JobBits";
import { ScopeMark, relatedEnd, scopeTip } from "./ScopeBits";
import { FileCount } from "./FilesBits";
import { TestCount, TestsWhy } from "./TestsBits";

// Where a GitHub job failed, as its completed hook read it from the runner (runners/diary.py).
export function why(job: Job): string | null {
  const ci = job.ci_result, state = stateOf(job);
  if (!ci?.step || !(FAILED.has(state) || state === "cancelled")) return null;
  return `In ${ci.step}${ci.message ? `: ${ci.message.replace(/\.$/, "")}` : ""}`;
}

// An upgrade's ending in its own words (design.md, An upgrade you can watch, Endings): a passed
// row was checked by the node's waiter, version and health, before it passed.
const UPGRADE_WORDS: Record<string, string> = { passed: "Upgraded", failed: "Not upgraded", interrupted: "Lost contact" };
export const wordOf = (job: Job) => (job.kind === "upgrade" && job.job !== "restart" ? UPGRADE_WORDS[stateOf(job)] : undefined);

export function DoneRow({ job, last }: { job: Job; last: "machine" | "finished" }) {
  const reason = why(job), tests = testsView(job), end = relatedEnd(job);
  return (
    <li className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-b border-line py-2">
      <Status state={end?.state ?? stateOf(job)} word={end?.word ?? wordOf(job)} tip={end ? scopeTip(job) : undefined}
        className="min-w-col-s self-center max-touch:min-w-0" />
      <div className="flex min-w-0 flex-1 basis-col-l flex-wrap items-baseline gap-x-3">
        <JobName job={job} /><RetiredMark on={job.retired} /><ScopeMark job={job} /><Branch name={branchOf(job)} /><JobId job={job} />
        <Source job={job} className="text-sm text-ink-2" />
        {reason && <span className="basis-full text-sm break-words text-ink-2">{reason}</span>}
        <TestsWhy view={tests} />
      </div>
      <span className="num inline-flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-2">
        <FileCount job={job} /><TestCount view={tests} /><span>{last === "machine" ? job.worker ?? "-" : clock(job.finished_at)}</span><Elapsed job={job} />
      </span>
    </li>
  );
}

export const DoneList = ({ jobs, last }: { jobs: Job[]; last: "machine" | "finished" }) => (
  <ol className="border-t border-line">{jobs.map((job) => <DoneRow key={job.job_id} job={job} last={last} />)}</ol>
);
