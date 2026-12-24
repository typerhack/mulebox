// What runs beside a machine's slots, under its cards (M16.18, the owner's pick: option A of
// part 1 of docs/design-system/m16/light-place.html): the job in the quick place as its one row
// (BesideRow.tsx), the light job as a short card with its output line, as it stays for minutes
// and must be told from a dead one. One heading says what both have in common: they take no slot.

import { Feather } from "lucide-react";

import { coresText } from "../../lib/doing";
import { bytes, stateOf } from "../../lib/format";
import type { Job } from "../../lib/types";
import { Status } from "../../ui/Status";
import { BesideRow } from "./BesideRow";
import { Branch, JobName, Marks, OfUsual, QuestionMark } from "./JobBits";
import { JobMenu } from "./JobMenu";
import { LooksLine } from "./LooksLine";
import { OutputRow } from "./OutputRow";
import { ScopeMark } from "./ScopeBits";

function LightCard({ job, cores, total }: { job: Job; cores: number | null | undefined; total: number }) {
  const memory = job.doing?.peak_memory;
  return (
    <article data-beside className="on-card job-card flex min-w-0 flex-wrap items-start gap-x-3 gap-y-2 rounded-m border border-line bg-surface-2 px-3 py-2">
      <Status state={stateOf(job)} iconOnly still={Boolean(job.paused)} className="mt-hair" />
      <div className="job-body grid min-w-0 flex-1 gap-1">
        <span className="flex min-w-0 flex-wrap items-baseline gap-x-3">
          <JobName job={job} /><ScopeMark job={job} /><Branch name={job.branch} />
          <span className="text-sm text-ink-2"><OfUsual job={job} /></span>
        </span>
        <OutputRow job={job} cores={cores} />
        <span className="flex flex-wrap items-center gap-x-3 text-sm text-ink-2">
          <span className="inline-flex items-center gap-1"><Feather aria-hidden className="size-icon-s" /><b className="font-semibold text-ink-1">Light</b></span>
          <span className="num">{coresText(job.doing?.cpu_pct)} cores</span>
          {typeof memory === "number" && <span className="num" title="The most memory it has held">{bytes(memory)}</span>}
        </span>
        <QuestionMark job={job} />
      </div>
      <span className="flex flex-none items-center gap-2"><Marks job={job} /><JobMenu job={job} total={total} /></span>
      <LooksLine job={job} />
    </article>
  );
}

export function Shelf({ jobs, cores, total }: { jobs: Job[]; cores: number | null | undefined; total: number }) {
  if (!jobs.length) return null;
  const quickFirst = [...jobs].sort((a, b) => Number(b.place === "quick") - Number(a.place === "quick"));
  return (
    <section aria-label="Beside the slots" className="shelf">
      <p className="flex flex-wrap items-baseline gap-x-3"><b className="font-semibold">Beside the slots</b><span className="text-sm text-ink-2">{jobs.length > 1 ? "These take no slot." : "It takes no slot."}</span></p>
      {quickFirst.map((job) => (job.place === "light" ? <LightCard key={job.job_id} job={job} cores={cores} total={total} />
        : <BesideRow key={job.job_id} job={job} total={total} />))}
    </section>
  );
}
