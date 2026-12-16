// A held card's end (M33.15, option A of design-system/m33/job-ends.html): the turning ring
// closes into a whole circle while it takes the result's colour, then the check, cross or ban
// line draws itself (styles/ended.css). The state word and the time say the result as the mark
// appears. Any other end (timed out, interrupted) swaps to its own icon, with nothing drawn.

import { duration, roughly, stateText } from "../../lib/format";
import type { Drawn } from "../../lib/ended";
import type { Job } from "../../lib/types";
import { Status } from "../../ui/Status";
import { Tip } from "../../ui/Tip";

// "ran": still the turning ring, as the running card had it; "shut": closing to the result;
// "told": the mark is drawn and the words say it.
export type EndPhase = "ran" | "shut" | "told";
export interface EndView { state: string; drawn: Drawn | null; phase: EndPhase }

// Lucide's circle-check, circle-x and ban marks, each drawn along its own path.
const GLYPHS: Record<Drawn, string[]> = {
  passed: ["m9 12 2 2 4-4"],
  failed: ["m15 9-6 6", "m9 9 6 6"],
  cancelled: ["M4.929 4.929 19.07 19.071"],
};

export function EndMark({ end }: { end: EndView }) {
  const { state, drawn, phase } = end;
  const word = phase === "told" ? stateText(state) : "Running";
  if (!drawn) return phase === "ran" ? <Status state="running" iconOnly size="l" className="mt-px" />
    : <Status state={state} iconOnly size="l" className="mt-px" />;
  return (
    <Tip text={word}>
      <span role="img" aria-label={word} className="mt-px inline-grid place-items-center">
        <svg viewBox="0 0 24 24" aria-hidden data-end={phase === "ran" ? undefined : drawn}
          data-told={phase === "told" ? "" : undefined}
          className="lucide status-icon end-mark size-icon-m" fill="none" stroke="currentColor"
          strokeLinecap="round" strokeLinejoin="round">
          <g className="end-turn"><circle className="end-ring" cx="12" cy="12" r="10" pathLength={1} /></g>
          {GLYPHS[drawn].map((d, index) => (
            <path key={d} d={d} pathLength={1} className={index ? "end-glyph end-second" : "end-glyph"} />
          ))}
        </svg>
      </span>
    </Tip>
  );
}

// The facts line once told: the result in ink, and its time beside the usual.
export function EndWords({ job, state }: { job: Job; state: string }) {
  const took = job.duration_s ?? job.elapsed_s;
  const time = typeof took === "number" ? `${state === "cancelled" ? "after" : "in"} ${duration(took)}` : null;
  return (
    <>
      <span className="font-semibold text-ink-1">{stateText(state)}</span>
      {time && (
        <span className="num whitespace-nowrap">
          {time}{job.usual_s ? <span title={`Usually ${duration(job.usual_s)}`}>, usually {roughly(job.usual_s)}</span> : null}
        </span>
      )}
    </>
  );
}
