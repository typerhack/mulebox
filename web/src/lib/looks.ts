// A running job's verdict, as its card and page word it (docs/design.md, A job that looks
// stuck). The judgement and its sentence are the coordinator's; this only names the verdict,
// gives it a level and picks the one figure for the card: how fast for a slow job, how long
// it has been quiet for the others. Working, an unknown verdict or none shows nothing.
// A quiet job that is fine (M33.13, docs/design-system/m33/quiet-working.html, placement 1) gets
// a calm verdict on the same line, in ink: "Quiet, still working" with what of its own moves,
// "Quiet, as usual" with how long it has been quiet against the stage's usual longest quiet.
// A calm verdict lives only as long as its evidence: past its `holds_until` on the node's clock
// (the move 30 s ago, the end of the usual quiet), or while the page is not connected, it is
// dropped, so the page never says "Quiet, as usual" for a quiet the history does not cover.

import { downloadView } from "./download";
import { duration } from "./format";
import type { Job } from "./types";

export type LooksLevel = "warning" | "info" | "danger" | "calm";
export interface LooksView {
  verdict: "slow" | "waiting" | "asking" | "stuck" | "quiet_working" | "quiet_usual";
  label: string;
  level: LooksLevel;
  figure: string | null;   // "12.0 KB/s", "quiet 5m 10s", "1m 10s, up to 2m 30s is usual here"
  text: string;            // the server's sentence; "" from a server that sent none
}

const SHOWN: Record<string, [string, LooksLevel]> = {
  slow: ["Slow", "warning"], waiting: ["Waiting on purpose", "info"],
  asking: ["Asks for input", "danger"], stuck: ["Looks stuck", "danger"],
  quiet_working: ["Quiet, still working", "calm"], quiet_usual: ["Quiet, as usual", "calm"],
};

// A calm verdict: the job is fine, so its card keeps the Output row in ink (OutputRow.tsx).
export const isCalm = (view: LooksView | null) => view?.level === "calm";

// How long it has been quiet: counted on from `since` between the server's updates, and never
// less than the server last said.
function quietFor(looks: NonNullable<Job["looks"]>, now: number): number | null {
  const told = typeof looks.quiet_s === "number" ? looks.quiet_s : null;
  const counted = typeof looks.since === "number" ? now - looks.since : null;
  return told === null ? counted : counted === null ? told : Math.max(told, counted);
}

function figureOf(job: Pick<Job, "looks" | "doing" | "kind">, verdict: LooksView["verdict"], now: number): string | null {
  const looks = job.looks;
  if (!looks) return null;
  if (verdict === "slow") return downloadView(job.doing?.download, job.kind === "runner")?.speed ?? null;
  if (verdict === "quiet_working") return looks.figure?.trim() || null;
  const quiet = quietFor(looks, now);
  if (verdict === "quiet_usual") {
    const usual = typeof looks.usual_gap_s === "number" ? `up to ${duration(looks.usual_gap_s)} is usual here` : null;
    return [quiet === null ? null : duration(quiet), usual].filter(Boolean).join(", ") || null;
  }
  return quiet === null ? null : `quiet ${duration(quiet)}`;
}

// Whether a calm verdict's evidence still holds at `now`; one with no end said holds none.
function holds(looks: NonNullable<Job["looks"]>, now: number, connected: boolean): boolean {
  return connected && typeof looks.holds_until === "number" && now <= looks.holds_until;
}

// `now` in epoch seconds, the node's clock; `connected`: the page hears the node now.
export function looksView(job: Pick<Job, "looks" | "doing" | "kind">, now: number, connected = true): LooksView | null {
  const looks = job.looks, shown = looks && SHOWN[looks.verdict];
  if (!looks || !shown) return null;
  if (shown[1] === "calm" && !holds(looks, now, connected)) return null;
  const verdict = looks.verdict as LooksView["verdict"];
  const slowLabel = job.doing?.download ? "Slow download" : "Slow";
  return {
    verdict, label: verdict === "slow" ? slowLabel : shown[0], level: shown[1],
    figure: figureOf(job, verdict, now), text: looks.text?.trim() ?? "",
  };
}

// The sentence after the bold label, without saying the label twice ("Looks stuck: no output").
export function afterLabel(view: LooksView): string {
  const { label, text } = view;
  if (!text.toLowerCase().startsWith(label.toLowerCase())) return text;
  const rest = text.slice(label.length).replace(/^[:.,]?\s*/, "");
  return rest ? rest[0].toUpperCase() + rest.slice(1) : "";
}
