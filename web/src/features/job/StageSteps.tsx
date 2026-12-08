// A running job's stages on its Progress panel (the owner's pick, option 3 of
// docs/design-system/progress/combined.html): even steps, a dot and the full name of each, the
// first at the bar's start and the last at its end; each says its times on hover or focus.
// StageTimes is the same stages as a table, under the bar on demand and in the steps' place on
// a narrow screen, where names would break.

import { Circle, CircleCheck, LoaderCircle } from "lucide-react";

import type { StepRow, StepState } from "../../lib/progress";

const WORD: Record<StepState, string> = { done: "done", now: "now", next: "next" };
const MARK = { done: CircleCheck, now: LoaderCircle, next: Circle };

export function StageSteps({ rows }: { rows: StepRow[] }) {
  return (
    <ol className="stage-steps" aria-label="Stages">
      {rows.map((row, index) => (
        <li key={`${row.name}-${index}`} tabIndex={0} data-state={row.state}
          aria-label={`${row.name}, ${WORD[row.state]}, ${row.tip}`}>
          <span aria-hidden className="dot" />
          <span aria-hidden className="name">{row.name}</span>
          <span aria-hidden className="tip">{row.tip}</span>
        </li>
      ))}
    </ol>
  );
}

export function StageTimes({ rows }: { rows: StepRow[] }) {
  return (
    <table className="data-table stage-times">
      <thead><tr><th scope="col">Stage</th><th scope="col" className="end">Took</th><th scope="col" className="end">Usually</th></tr></thead>
      <tbody>
        {rows.map((row, index) => {
          const Mark = MARK[row.state];
          return (
            <tr key={`${row.name}-${index}`} data-state={row.state}>
              <th scope="row">
                <span className="inline-flex min-w-0 items-center gap-2">
                  <Mark aria-hidden className="mark size-icon-s" />
                  <span className="sr-only">{WORD[row.state]}: </span>
                  <span className="min-w-0 break-words">{row.name}</span>
                </span>
              </th>
              <td className="num end">{row.took ?? ""}</td>
              <td className="num end text-ink-3">{row.usual ?? ""}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
