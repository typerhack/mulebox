// History's Kind cell (M33.14): the kind's mark, and on a smart CI run one line with what the
// node answered: "Skipped: passed on the node in job 7F3K2A", linked to that job, where the node
// proved its yes skipped steps (M34.8), else "The node said yes: passed in job 7F3K2A", or "The node
// said no: the node had no pass of these files", never what the workflow did with it. A run the node's answers cannot be matched to
// says nothing more (coordinator/smart_answers.py).

import { jobHref } from "../../lib/format";
import { fullWhy, lastAnswer, shortOf } from "../../lib/runKinds";
import { provenSkip } from "../../lib/skipWhy";
import type { Job, SmartAnswer } from "../../lib/types";
import { KindMark } from "../jobs/KindBits";

export function AnswerLine({ answer }: { answer: SmartAnswer }) {
  if (!answer.passed) return <span className="block text-sm text-ink-2">The node said no: {fullWhy(answer.why)}</span>;
  // "Skipped" only where the node proved its yes skipped steps (M34.8, coordinator/skip_proof.py).
  return (
    <span className="block text-sm text-ink-2">
      {answer.skipped?.length ? "Skipped: passed on the node" : "The node said yes: passed"}
      {answer.job_id && <> in <a href={jobHref({ job_id: answer.job_id })} className="font-medium text-ink-1 underline">job {shortOf(answer.job_id)}</a></>}
    </span>
  );
}

export function KindCell({ job }: { job: Job }) {
  const answer = provenSkip(job.smart) ?? lastAnswer(job);
  return (
    <>
      <KindMark job={job} />
      {answer && <AnswerLine answer={answer} />}
    </>
  );
}
