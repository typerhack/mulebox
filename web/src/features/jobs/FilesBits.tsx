// The files a finished job kept, on its row (design-system/files/, the hint of option A with
// option B's panel, the user's pick): a quiet paperclip and the count, before the tests, the
// node and the run time. Everything else about them is on the job's page.

import { Paperclip } from "lucide-react";

import { filesSaid } from "../../lib/files";
import type { Job } from "../../lib/types";

export function FileCount({ job }: { job: Job }) {
  const count = job.files?.count ?? 0;
  if (job.state !== "finished" || !job.files || !count) return null;
  return (
    <span title={`${filesSaid(job.files)}. Its page has them.`} className="inline-flex items-center gap-1 font-medium whitespace-nowrap text-ink-1">
      <Paperclip aria-hidden className="status-icon size-icon-s text-ink-2" />
      <span className="num">{count}</span>
      <span className="font-normal text-ink-2">{count === 1 ? "file" : "files"}</span>
    </span>
  );
}
