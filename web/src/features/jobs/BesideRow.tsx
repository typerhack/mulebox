// The job in a machine's quick place (docs/design.md, Order modes and the quick lane): one slim
// row on the shelf under the lane's cards (Shelf.tsx), not a card of its own, as it is gone in
// seconds and a card that comes and goes would shake the running half.

import { Rabbit } from "lucide-react";

import { stateOf } from "../../lib/format";
import type { Job } from "../../lib/types";
import { Status } from "../../ui/Status";
import { Branch, JobName, Marks, OfUsual, QuestionMark } from "./JobBits";
import { ScopeMark } from "./ScopeBits";
import { JobMenu } from "./JobMenu";

export function BesideRow({ job, total }: { job: Job; total: number }) {
  return (
    <div data-beside className="on-card flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 rounded-m border border-line bg-surface-2 px-3 py-2">
      <Status state={stateOf(job)} iconOnly still={Boolean(job.paused)} />
      <div className="flex min-w-0 flex-1 basis-col-m flex-wrap items-baseline gap-x-3">
        <JobName job={job} /><ScopeMark job={job} /><Branch name={job.branch} />
        <span className="flex basis-full items-start gap-1 text-sm text-ink-2">
          <Rabbit aria-hidden className="mt-hair size-icon-s flex-none" />
          <span>in the quick place</span>
        </span>
        <QuestionMark job={job} />
      </div>
      <span className="ml-auto inline-flex items-center gap-2 text-sm text-ink-2"><OfUsual job={job} /><Marks job={job} /><JobMenu job={job} total={total} /></span>
    </div>
  );
}
