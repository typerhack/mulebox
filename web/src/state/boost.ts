// A boost that moved (M16.9): one running job per machine is boosted, so boosting another
// running job there takes the boost over, and the reply names the jobs that lost it
// (`boost_taken_from`). Wherever the boost was asked from, a job's three dots or its page, a
// toast says which job is back to normal, and the same stays under "Done lately" in the notices.

import { jobHref, jobName, shortId } from "../lib/format";
import type { Job } from "../lib/types";
import { queueStore } from "./live";
import { say } from "./notices";

export function sayBoost(job: Job, reply: unknown): void {
  const taken = (reply as { boost_taken_from?: string[] } | null)?.boost_taken_from ?? [];
  if (!taken.length) return;
  const running = queueStore.get().snapshot?.running ?? [];
  const names = taken.map((id) => {
    const found = running.find((other) => other.job_id === id);
    return found ? jobName(found) : shortId({ job_id: id });
  });
  const where = job.worker ? ` on ${job.worker}` : "";
  say({
    head: `${jobName(job)} has the boost${where} now.`,
    rest: `${names.join(", ")} ${names.length === 1 ? "is" : "are"} back to normal: one running job per machine is boosted.`,
    link: { href: jobHref({ job_id: taken[0] }), text: taken.length === 1 ? "Open the job that lost it" : "Open the first that lost it" },
  }, { keep: true });
}
