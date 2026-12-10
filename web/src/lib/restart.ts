// An upgrade card while the page cannot hear the coordinator (M32.5; design.md, An upgrade you
// can watch, The restart). The card stays as last heard: its bars and steps are drawn at the time
// the page last heard anything, and only the clock runs. On the dashboard's own node the
// coordinator restarts in the middle of the upgrade, so a gap there is said as a restart; one far
// longer than a restart is said as silence, with how long. A worker-only node's upgrade does not
// restart the coordinator, so its card says nothing of a restart.

import type { Job } from "./types";

export const SILENT_FLOOR_S = 120;  // never "no word" sooner than this
const RESTART_TIMES = 4;             // nor sooner than four usual restarts

export interface Gap {
  kind: "restarting" | "silent";
  node: string;
  heard: number;          // wall seconds the page last heard from the coordinator
  quiet_s: number;        // seconds since
  restart_s: number | null;  // how long a restart usually takes on this node
}

// `heard` is null while the page is connected; `host` the dashboard's own node, null when unknown
// (a coordinator before machines said so, or none heard yet), taken as the node upgraded.
export function gapOf(job: Job, heard: number | null, host: string | null, now: number): Gap | null {
  if (heard === null || job.kind !== "upgrade" || job.section === "recent" || job.state !== "running") return null;
  const node = job.worker ?? job.pinned_worker ?? "the node";
  if (host !== null && node !== host) return null;
  const restart = job.upgrade_usual?.stages?.restart ?? null;
  const quiet = Math.max(0, now - heard);
  const limit = Math.max(SILENT_FLOOR_S, RESTART_TIMES * (restart ?? 0));
  return { kind: quiet > limit ? "silent" : "restarting", node, heard, quiet_s: quiet, restart_s: restart };
}
