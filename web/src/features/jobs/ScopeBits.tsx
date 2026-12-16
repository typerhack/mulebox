// Related or full (M33.12, design-system/m33/related-full.html, option C): a related run, which
// ran only the tests a change reaches, is marked until it ends and then ends in words of its own,
// never the pass's green; a full run of a project's gate job is marked "Full gate" throughout.

import { ListFilter, ShieldCheck } from "lucide-react";

import { stateOf } from "../../lib/format";
import type { Job } from "../../lib/types";
import { cx } from "../../ui/cx";
import { Tip } from "../../ui/Tip";

const related = (job: Job) => job.kind === "job" && job.scope === "related";
const fullName = (job: Job) => job.narrows ?? "check";

export const scopeTip = (job: Job) => (related(job)
  ? `Ran only the tests this change reaches. Not a pass of the gate: the full ${fullName(job)} is.`
  : "Runs everything. Its pass is the one that counts, and the one CI asks this node about.");

// A related run that ended: its state and word in place of today's (Status.tsx has their looks).
export function relatedEnd(job: Job): { state: string; word: string } | null {
  if (!related(job) || job.state !== "finished") return null;
  const state = stateOf(job);
  if (state === "passed") {
    return job.tests?.verdict === "unreached" ? { state: "unreached", word: "No test reached" }
      : { state: "related_passed", word: "Related passed" };
  }
  return state === "failed" ? { state: "related_failed", word: "Related failed" } : null;
}

// The mark beside a job's name: a related run until it ends, a full gate always.
export function ScopeMark({ job, className }: { job: Job; className?: string }) {
  const isRelated = related(job);
  if (!(isRelated ? !relatedEnd(job) : job.gate)) return null;
  const Icon = isRelated ? ListFilter : ShieldCheck;
  return (
    <Tip text={scopeTip(job)}>
      {/* Its text gives the baseline, so beside a job's name it sits on the name's line, not raised by its icon. */}
      <span tabIndex={0} className={cx("inline-flex items-baseline gap-1 text-sm font-medium whitespace-nowrap text-ink-1", className)}>
        <Icon aria-hidden className="size-icon-s self-center" />
        {isRelated ? <span>Related<span className="font-normal text-ink-2">, for <code>{fullName(job)}</code></span></span> : <span>Full gate</span>}
      </span>
    </Tip>
  );
}

// The tip written out, under a job page's head.
export function ScopeSentence({ job }: { job: Job }) {
  if (related(job)) {
    const name = <code>{fullName(job)}</code>;
    return (
      <p className="basis-full text-sm text-ink-2">
        <b className="font-semibold text-ink-1">Related tests only.</b>{" "}
        {job.state === "finished"
          ? <>The tests this change reaches ran, standing in for {name}. Not a pass of the gate: run the full <code>mulebox check</code> before this counts.</>
          : <>It runs the tests this change reaches, standing in for {name} while the work goes on. Whatever it ends as, the gate is still the full <code>mulebox check</code>.</>}
      </p>
    );
  }
  if (!job.gate) return null;
  return (
    <p className="basis-full text-sm text-ink-2">
      <b className="font-semibold text-ink-1">The full gate.</b> It runs every test. Its pass is the one that counts for these files, and the one CI asks this node about.
    </p>
  );
}
