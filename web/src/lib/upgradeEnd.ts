// How the last upgrade ended, as the page itself checked it (M32.5; design.md, An upgrade you can
// watch, Endings). A row that passed is said "Upgraded to X" only once the page has heard the
// node answer as X after the row ended: for the dashboard's own node from its `/healthz` (the
// version it serves, and `ok`), for another node from the version it last reported, online. Until
// then it is being checked, for CHECK_BOUND_S at most: past that the page says plainly the node has
// not answered as X (`unconfirmed`), and keeps asking. A failed row is "Not upgraded"; one let go at its limit is lost contact.
// Said for the upgrade that ended last, within SHOWN_S, until the viewer dismisses it.

import type { Job, Machine } from "./types";

export const SHOWN_S = 15 * 60;
export const CHECK_BOUND_S = 3 * 60;

// What the page read of a node: its version, whether it is up, and whether it was read after the
// row ended (`fresh`).
export interface Answer { version: string | null; ok: boolean; fresh: boolean }

export type EndKind = "upgraded" | "checking" | "unconfirmed" | "differs" | "failed" | "lost";
export interface Ending { kind: EndKind; job: Job; node: string; target: string; answers: string | null }

const isUpgrade = (job: Job) => job.kind === "upgrade" && job.job !== "restart";
const outcome = (job: Job) => job.shown_state ?? job.outcome ?? job.state;

// The upgrade that ended last and is still worth a word, or null. Cancelled ones are not: the
// person who cancelled it knows. `kept` holds upgrades the page already followed: the queue sends
// only the last 20 finished jobs, so a busy node could push one out before its 15 minutes.
export function lastEnded(recent: Job[], now: number, dismissed: ReadonlySet<string> = new Set(),
                          kept: Job[] = []): Job | null {
  const known = new Map(kept.map((job) => [job.job_id, job]));
  for (const job of recent) known.set(job.job_id, job);
  const ended = [...known.values()].filter((job) => isUpgrade(job) && job.finished_at && now - job.finished_at < SHOWN_S
    && outcome(job) !== "cancelled" && !dismissed.has(job.job_id));
  return ended.sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0))[0] ?? null;
}

// The node's answer as the page knows it; null until the machine list has come, so a node is
// never checked against another's answer.
// - The dashboard's own node (`host`) from `/healthz`. `health.at` is when this browser asked,
//   by its own clock, so it counts only when asked after `seen`, the time this browser first saw
//   the row ended (the two clocks are never compared); and only an `ok` of true is healthy.
// - Another node from the version it reported, online. Its report of the new version counts from
//   the moment its install began (`started_at`): the old version cannot be reported as the new one,
//   and the report may come before the row ends, after which a heartbeat sends no new event
//   (dashboard/machines.py, fingerprint). Any other answer counts only once reported after the end.
export function answerOf(job: Job, machines: Machine[] | null, health: { version?: string; ok?: boolean; at?: number },
                         seen: number): Answer | null {
  if (!machines) return null;
  const node = job.worker ?? job.pinned_worker;
  const machine = machines.find((one) => one.name === node);
  if (!machine) return null;
  if (machine.host) {
    return health.at ? { version: health.version ?? null, ok: health.ok === true, fresh: health.at >= seen } : null;
  }
  if (!machine.last_seen) return null;
  const version = machine.version ?? null, ok = machine.state !== "offline";
  const since = version === job.branch && ok ? job.started_at ?? job.finished_at : job.finished_at;
  return { version, ok, fresh: machine.last_seen >= (since ?? Infinity) };
}

// `waited_s`: how long this page has been checking, by its own clock, since it saw the row ended.
export function endingOf(job: Job, answer: Answer | null, waited_s = 0): Ending {
  const node = job.worker ?? job.pinned_worker ?? "the node", target = job.branch ?? "?";
  const base = { job, node, target, answers: answer?.version ?? null };
  const state = outcome(job);
  if (state === "interrupted") return { ...base, kind: "lost" };
  if (state !== "passed") return { ...base, kind: "failed" };
  if (!answer?.fresh) return { ...base, kind: waited_s > CHECK_BOUND_S ? "unconfirmed" : "checking" };
  return { ...base, kind: answer.ok && answer.version === target ? "upgraded" : "differs" };
}
