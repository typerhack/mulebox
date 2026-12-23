// On a job, where it goes and why (M27.11, part 3 of docs/design-system/m27/placement.html): the
// node picked for it (coordinator/picks.py) and why the node that runs it took it
// (coordinator/job_places.py), in one line. The reasons are the coordinator's own words.

import { RUNNING, WAITING, jobName } from "./format";
import { askerOf } from "./pauses";
import type { Job, NodePick } from "./types";

export type WhereIcon = "order" | "agent" | "person" | "only";
export interface WhereLine { icon: WhereIcon; before: string; node: string; after: string; asks?: boolean }

const chooser = (pick: NodePick) => askerOf({ kind: "job", target: "", by: pick.by });
const iconOf = (pick: NodePick): WhereIcon => (pick.by?.agent ? "agent" : "person");
const reason = (pick: NodePick) => (pick.why ? `: ${pick.why}` : "");

export function whereLine(job: Job): WhereLine | null {
  const { pick, placed } = job;
  if (WAITING.has(job.state)) {
    if (!pick || pick.state === "declined") return null;
    if (pick.state === "waiting") {
      return { icon: iconOf(pick), before: `${chooser(pick)} wants `, node: pick.node, after: reason(pick), asks: true };
    }
    return { icon: iconOf(pick), before: pick.only ? "Waits for " : "Goes first to ", node: pick.node, after: `, chosen by ${chooser(pick)}${reason(pick)}` };
  }
  if (!job.worker || !(RUNNING.has(job.state) || job.state === "finished")) return null;
  if (placed) return { icon: placed.why.startsWith("no other node") ? "only" : "order", before: "", node: placed.node, after: `: ${placed.why}` };
  if (pick?.state !== "in_force" || pick.node !== job.worker) return null;
  return { icon: iconOf(pick), before: "", node: pick.node, after: `, chosen by ${chooser(pick)}${reason(pick)}` };
}

// The picks that wait for the owner, a sharded job's as one: each shard has its own.
export interface PickAsk { key: string; jobs: Job[]; pick: NodePick; name: string }
export function pickAsks(queued: Job[]): PickAsk[] {
  const found = new Map<string, PickAsk>();
  for (const job of queued) {
    const pick = job.pick;
    if (pick?.state !== "waiting" || !WAITING.has(job.state)) continue;
    const key = `${job.group ?? `${job.job_id}:${pick.at}`}:${pick.node}`, had = found.get(key);
    if (had) had.jobs.push(job);
    else found.set(key, { key, jobs: [job], pick, name: jobName(job) });
  }
  return [...found.values()];
}
export const pickId = (job: Job) => `${job.job_id}:${job.pick?.at}`;
export const chooserOf = chooser;
