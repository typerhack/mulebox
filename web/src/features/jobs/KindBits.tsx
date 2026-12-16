// What kind of run a job is, as one mark (M33.14, design-system/m33/run-kinds.html, option A):
// the kind's outline icon and word in ink, a related run with the job it stands in for, a smart
// CI run with "smart". History's Kind column, the waiting list's Kind column and the job page's
// line all draw it from here (lib/runKinds.ts), so the words are the same everywhere.

import { fullName, kindLook, lastAnswer, runKind } from "../../lib/runKinds";
import type { Job } from "../../lib/types";
import { cx } from "../../ui/cx";

export function KindMark({ job, className }: { job: Job; className?: string }) {
  const look = kindLook(job), kind = runKind(job);
  return (
    <span title={look.what} className={cx("inline-flex min-w-0 items-baseline gap-2 font-medium text-ink-1", className)}>
      <look.Icon aria-hidden className="size-icon-s flex-none self-center" />
      <span className="min-w-0">
        {look.word}
        {kind === "related" && <span className="font-normal text-ink-2">, for <code>{fullName(job)}</code></span>}
        {kind === "ci" && lastAnswer(job) && <span className="font-normal text-ink-2">, smart</span>}
      </span>
    </span>
  );
}
