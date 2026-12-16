// A GitHub run's card says what the node answered it (M34.8, card variant 1 of
// design-system/m34/skipped-why.html), one line among its facts: "Tests skipped: passed on the
// node in job 7F3K2A" only when the node proved that its yes skipped steps of this run
// (coordinator/skip_proof.py); a yes it cannot show skipped anything says only what the node said.
// A run the node said no to, or one with no answer, keeps today's card.

import { jobHref } from "../../lib/format";
import { lastAnswer, shortOf } from "../../lib/runKinds";
import { provenSkip } from "../../lib/skipWhy";
import type { Job } from "../../lib/types";

export function SkipLine({ job }: { job: Job }) {
  if (job.kind !== "runner") return null;
  const proven = provenSkip(job.smart);
  const answer = proven ?? lastAnswer(job);
  if (!answer?.passed) return null;
  const link = answer.job_id && <> in <a href={jobHref({ job_id: answer.job_id })} className="font-medium text-ink-1 underline">job {shortOf(answer.job_id)}</a></>;
  return <p className="text-sm text-ink-2">{proven ? "Tests skipped: passed on the node" : "The node said these files passed"}{link}</p>;
}
