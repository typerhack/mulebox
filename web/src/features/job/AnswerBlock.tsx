// The node's answer under the step that asked it (M34.8, option C of
// design-system/m34/skipped-why.html): what was asked, what the node said, and what followed.
// A yes names the job its pass rests on, when that passed and how long it took. What followed is
// said only when the node proved it (coordinator/skip_proof.py): the steps this answer skipped,
// with the time saved. Anything else, a no included, has no "So": what a workflow does with the
// answer elsewhere (another job, a condition of another shape) is not known here.

import type { ReactNode } from "react";

import { clockTime, duration, jobHref } from "../../lib/format";
import { savedText, shortOf } from "../../lib/runKinds";
import { stepList } from "../../lib/skipWhy";
import type { SmartAnswer } from "../../lib/types";

interface Props { answer: SmartAnswer }

const sentence = (text: string) => `${text.charAt(0).toUpperCase()}${text.slice(1).replace(/\.?$/, ".")}`;

function said(answer: SmartAnswer): ReactNode {
  if (!answer.passed) return <><b>No.</b> {sentence(answer.why)}</>;
  return (
    <>
      <b>Yes.</b> The full gate passed them
      {answer.job_id && <> in <a href={jobHref({ job_id: answer.job_id })} className="font-medium text-ink-1 underline">job {shortOf(answer.job_id)}</a></>}
      {answer.passed_at ? ` at ${clockTime(answer.passed_at)}` : ""}.
      {typeof answer.took_s === "number" ? ` It took ${duration(answer.took_s)}.` : ""}
    </>
  );
}

function followed(answer: SmartAnswer): ReactNode {
  const skipped = answer.passed ? (answer.skipped ?? []).map((step) => step.name) : [];
  if (!skipped.length) return null;
  const saved = savedText(answer);
  return <>{stepList(skipped)} {skipped.length === 1 ? "was" : "were"} skipped.{saved ? <> <b>{sentence(saved)}</b></> : null}</>;
}

export function AnswerBlock({ answer }: Props) {
  const then = followed(answer);
  return (
    <dl className="ci-answer" aria-label="The node's answer">
      <dt>Asked</dt>
      <dd>Has <code>{answer.job}</code> already passed on this node for exactly these files?</dd>
      <dt>The node said</dt>
      <dd>{said(answer)}</dd>
      {then && <><dt>So</dt><dd>{then}</dd></>}
    </dl>
  );
}
