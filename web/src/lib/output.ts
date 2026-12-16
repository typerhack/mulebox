// What a running card with no progress bar says about its output (M33.9, option A of
// docs/design-system/m33/live-card.html): the last line and how long ago it came. A line within
// FRESH_S is fresh (a cursor blinks after it); from QUIET_S on it dims, as the job has gone quiet,
// unless a calm verdict holds (`calm`, M33.13): the job is fine, so its line keeps its ink. A line
// of a runner's dots never comes here: the worker counts them and sends the last other line.
// A boosted job using little while cores sit free says why, so a low figure is not read as a
// boost that does nothing (M16.14).

import { duration } from "./format";
import type { Doing } from "./types";

export const FRESH_S = 10;
export const QUIET_S = 30;  // lib/quiet.ts's line: from here a job is quiet
const FREE_CORES = 1;       // at least a whole core free on its node beside it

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

// "Boosted, using what it asks": only for a boosted job whose node has cores to spare.
export function boostedLittle(boost: boolean | undefined, free: number | null): boolean {
  return Boolean(boost) && free !== null && free >= FREE_CORES;
}
