// A waiting row's start in words (M16.13, the owner's pick: option A of
// docs/design-system/m16/start-estimate.html). The column's heading says "about" once, so a cell
// is a bare figure: "now" under a minute, else to the minute. A start that is not known is never
// a figure; a paused job starts "when resumed", and one that only waits for another job to end,
// with no telling when, "when free": never "now".

import { jobName } from "./format";
import type { Choice, Estimate, Job } from "./types";

const NOW_S = 60;

export function inAbout(seconds: number): string {
  if (seconds < NOW_S) return "now";
  const minutes = Math.round(seconds / 60);
  const h = Math.floor(minutes / 60), m = minutes % 60;
  return h ? `${h}h ${String(m).padStart(2, "0")}m` : `${m}m`;
}

export interface StartView {
  figure: string | null;    // null: not known
  end: string | null;       // "done in about 7m", or why it is not known
  paused: boolean;
  freeing: boolean;         // the figure is "when free"
  waits: string | null;     // "starts when docs-site / links on its branch ends"
  unknown: string | null;   // "docs-site / links ahead has no known end yet"
  cancel: string | null;    // "done about 32m into GitHub's 30m limit"
}

function named(id: string, rows: Job[]): string {
  const row = rows.find((j) => j.job_id === id);
  return row ? jobName(row) : id.slice(-6);
}

// Who ahead has no known end, by name when the queue has them, else by their short ids: a job with
// too few runs to time it, a hold, or a job on a node that is offline (start_estimate.py).
function aheadText(ids: string[], rows: Job[]): string {
  const names = ids.map((id) => named(id, rows));
  return `${names.join(", ")} ahead ${names.length === 1 ? "has" : "have"} no known end yet`;
}

export function startView(est: Estimate | null | undefined, now: number, rows: Job[] = []): StartView | null {
  if (!est) return null;
  const paused = est.none === "paused";
  const unknown = est.unknown_ahead?.length ? aheadText(est.unknown_ahead, rows) : null;
  if (typeof est.start_at !== "number") {
    return { figure: paused ? "when resumed" : null, end: null, paused, freeing: false, waits: null, unknown, cancel: null };
  }
  const soon = est.start_at - now < NOW_S;
  const freeing = soon && Boolean(est.after || est.late);
  const waits = est.after ? `starts when ${named(est.after, rows)} on its branch ends`
    : soon && est.late ? `starts when ${named(est.late, rows)} ends, past its usual time` : null;
  const end = typeof est.end_at === "number" ? `done in about ${inAbout(est.end_at - now)}`
    : "its end is not known: too few runs to time it yet";
  let cancel: string | null = null;
  if (est.likely_cancelled) {
    const into = typeof est.end_at === "number" && typeof est.sent_at === "number"
      ? Math.ceil((est.end_at - est.sent_at) / 60) : null;  // up, so an overrun never reads as the limit
    cancel = into !== null && est.limit_min ? `done about ${into}m into GitHub's ${est.limit_min}m limit`
      : "its estimated end passes GitHub's time limit";
  }
  return { figure: freeing ? "when free" : inAbout(Math.max(0, est.start_at - now)), end, paused, freeing, waits, unknown, cancel };
}

// A choice's words: its name, and what it would change.
export function choiceText(choice: Choice, now: number): { name: string; gives: string } | null {
  if (choice.kind === "boost") {
    const when = typeof choice.start_at === "number" ? inAbout(Math.max(0, choice.start_at - now)) : null;
    return { name: "Boost", gives: when === "now" ? "starts now" : when ? `starts in about ${when}` : "goes first" };
  }
  if (choice.kind === "elsewhere" && choice.node) {
    return { name: `${choice.node} is free now`, gives: `sent again with --on ${choice.node} it starts now` };
  }
  if (choice.kind === "github") {
    return { name: "GitHub's own runners", gives: "no wait in this line; a change to runs-on in the workflow" };
  }
  return null;
}
