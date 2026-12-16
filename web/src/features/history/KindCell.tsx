// History's Kind cell (M33.14): the kind's mark, and on a smart CI run one line with what the
// node answered: "Skipped: passed on the node in job 7F3K2A", linked to that job, or "Ran in
// full: the node had no pass of these files". A run the node's answers cannot be matched to
// says nothing more (coordinator/smart_answers.py).

import { jobHref } from "../../lib/format";
import { fullWhy, lastAnswer, shortOf } from "../../lib/runKinds";
import type { Job, SmartAnswer } from "../../lib/types";
import { KindMark } from "../jobs/KindBits";

export function AnswerLine({ answer }: { answer: SmartAnswer }) {
  if (!answer.passed) return <span className="block text-sm text-ink-2">Ran in full: {fullWhy(answer.why)}</span>;
  return (
    <span className="block text-sm text-ink-2">
      Skipped: passed on the node
      {answer.job_id && <> in <a href={jobHref({ job_id: answer.job_id })} className="font-medium text-ink-1 underline">job {shortOf(answer.job_id)}</a></>}
    </span>
  );
}

export function KindCell({ job }: { job: Job }) {
  const answer = lastAnswer(job);
  return (
    <>
      <KindMark job={job} />
      {answer && <AnswerLine answer={answer} />}
    </>
  );
}
