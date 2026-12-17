// What a running card with no progress bar says about its output (M33.9, option A of
// docs/design-system/m33/live-card.html): the last line and how long ago it came. A line within
// FRESH_S is fresh (a cursor blinks after it); from QUIET_S on it dims, as the job has gone quiet,
// unless a calm verdict holds (`calm`, M33.13): the job is fine, so its line keeps its ink. A line
// of a runner's dots never comes here: the worker counts them and sends the last other line.
// A boosted job that is not short of CPU says so, so a low figure is not read as a boost that
// does nothing (M16.14): its tasks waited for a core under WAITING_FEW_PCT of the last 10 s
// (`cpu_waiting_pct`, the kernel's CPU pressure of its groups; common/boost_use.py says the same
// in `mulebox status`). From a worker that does not read the pressure, the card falls back to
// the cores free on its node. A boost that reaches only part of the job (`boost_reach`
// `partial`: some of its containers sit outside its slice) says how many, in place of that line.

import { duration } from "./format";
import type { Doing } from "./types";

export const FRESH_S = 10;
export const QUIET_S = 30;  // lib/quiet.ts's line: from here a job is quiet
const FREE_CORES = 1;       // at least a whole core free on its node beside it
export const WAITING_FEW_PCT = 10;  // common/boost_use.py's line

export interface OutputView {
  line: string;
  ago: string;
  fresh: boolean;
  old: boolean;
}

export function outputView(doing: Doing | null | undefined, now: number, calm = false): OutputView | null {
  const line = doing?.last_line?.trim();
  const at = doing?.output_at;
  if (!line || typeof at !== "number") return null;
  const age = Math.max(0, now - at);
  return { line, ago: `${duration(age)} ago`, fresh: age < FRESH_S, old: age >= QUIET_S && !calm };
}

// Cores free on the job's node, from the node's CPU in percent of the whole machine; null when
// either is unknown.
export function freeCores(cores: number | null | undefined, machinePct: number | null | undefined): number | null {
  if (!cores || typeof machinePct !== "number") return null;
  // to a hundredth, so 10 cores at 90% are one core free, not 0.9999...
  return Math.max(0, Math.round(cores * (100 - machinePct)) / 100);
}

// "Boosted, using what it asks": the evidence for it, or null when a boosted job may be short,
// is not boosted, or nothing tells. `waited` is the kernel's word when the worker read it, else
// `free`, the cores free on its node.
export type UsingEvidence = { waited: number } | { free: number };

// Said only with figures to say it with: the node's cores known and a real reading of the
// job's own CPU (none on its first sample), so the line never reads "of  cores".
export function boostedLittle(boost: boolean | undefined, waiting: number | null | undefined,
                              free: number | null, cores: number | null | undefined,
                              cpu: number | null | undefined): UsingEvidence | null {
  if (!boost || !cores || typeof cpu !== "number") return null;
  if (typeof waiting === "number") return waiting < WAITING_FEW_PCT ? { waited: waiting } : null;
  return free !== null && free >= FREE_CORES ? { free } : null;
}

// The evidence in the card's words (common/boost_use.py `waited_text`).
export function usingText(evidence: UsingEvidence): string {
  if ("free" in evidence) return "with cores free beside it";
  if (evidence.waited < 1) return "never waited for a core in the last 10 s";
  return `waited for a core ${Math.round(evidence.waited)}% of the last 10 s`;  // halves up, as boost_use.whole
}

// "Boosted; 2 containers out of its reach" (common/boost_use.py `reach_text`), or null unless a
// boosted job's boost misses some of its containers.
export function reachText(boost: boolean | undefined, doing: Doing): string | null {
  const count = doing.boost_outside;
  if (!boost || doing.boost_reach !== "partial" || typeof count !== "number" || count < 1) return null;
  return `Boosted; ${count} container${count === 1 ? "" : "s"} out of its reach`;
}
