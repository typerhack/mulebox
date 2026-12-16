// The job page's line under its title (M33.14, option A): on every job, the kind in bold and in a
// sentence what that means for this job. A smart CI run says what the node answered, with a link
// to the job its skip rested on, when it passed and about how long the skip saved.

import type { ReactNode } from "react";

import { clockTime, jobHref } from "../../lib/format";
import { fullName, fullWhy, kindLook, lastAnswer, runKind, savedText, shortOf } from "../../lib/runKinds";
import { provenSkip } from "../../lib/skipWhy";
import type { Job } from "../../lib/types";

function said(job: Job): [ReactNode, ReactNode] {
  const done = job.state === "finished";
  switch (runKind(job)) {
    case "gate":
      return [<>Full gate{job.branch && <> for <code>{job.branch}</code></>}.</>,
        done ? "It ran every test. Its pass is the one that counts for these files, and the one CI asks this node about."
          : "It runs every test. Its pass is the one that counts for these files, and the one CI asks this node about."];
    case "related":
      return [<>Related, for <code>{fullName(job)}</code>.</>,
        done ? <>Only the tests this change reaches ran. Not a pass of the gate: the full <code>mulebox check</code> is.</>
          : <>It runs only the tests this change reaches, standing in for <code>{fullName(job)}</code> while the work goes on. The gate is still the full <code>mulebox check</code>.</>];
    case "ci": {
      // A skip is said only where the node proved it (M34.8, coordinator/skip_proof.py).
      const proven = provenSkip(job.smart);
      const answer = proven ?? lastAnswer(job);
      if (!answer) return ["CI run.", "A GitHub Actions run on this node's runner."];
      // A no says only what the node answered: what the workflow then ran is its own.
      if (!answer.passed) return ["CI run, smart: the node said no.", `It asked the node: ${fullWhy(answer.why)}.`];
      const saved = savedText(answer);
      return [proven ? "CI run, smart: skipped." : "CI run, smart: the node said yes.", <>
        It asked the node, and these files had already passed the full gate
        {answer.job_id && <> in <a href={jobHref({ job_id: answer.job_id })} className="font-medium text-ink-1 underline">job {shortOf(answer.job_id)}</a></>}
        {answer.passed_at ? ` at ${clockTime(answer.passed_at)}` : ""}.
        {proven ? ` Steps that wait on the answer were skipped${saved ? `, ${saved}` : ""}.` : ""}</>];
    }
    case "upgrade":
      return job.job === "restart" ? ["Restart.", "mulebox restarting its services on this node. Nothing new starts here before it."]
        : ["Upgrade.", "mulebox upgrading this node. Nothing new starts here before it."];
    case "hold":
      return ["Hold.", "A person's hold on this node's slots. It runs nothing."];
    default:
      return ["Ordinary job.", "Sent by an agent or the owner. It is not the project's gate, so CI does not ask about it."];
  }
}

export function KindLine({ job }: { job: Job }) {
  const look = kindLook(job);
  const [lead, rest] = said(job);
  return (
    <div className="basis-full">
      <p className="flex max-w-read items-start gap-2 text-ink-2">
        <look.Icon aria-hidden className="mt-1 size-icon flex-none text-ink-1" />
        <span><b className="font-semibold text-ink-1">{lead}</b> {rest}</span>
      </p>
    </div>
  );
}
