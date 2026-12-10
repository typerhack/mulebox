// The ended upgrade the page follows (M32.5; lib/upgradeEnd.ts): the queue sends only the last 20
// finished jobs, so a busy node can push it out before its 15 minutes. Kept here, not in the view,
// so a reload for a new version or build carries it (lib/carry.ts) and the new page still says how
// it ended.

import type { Job } from "../lib/types";

const followed = new Map<string, Job>();

// The one upgrade followed now, replacing any before it.
export function follow(jobs: Job[]): void {
  followed.clear();
  for (const job of jobs) if (job?.job_id) followed.set(job.job_id, job);
}

export const followedJobs = (): Job[] => [...followed.values()];
