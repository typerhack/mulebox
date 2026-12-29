// The steps of connecting, each done, going, failed or still to come.

import { CircleCheck, CircleDashed, CircleX, LoaderCircle } from "lucide-react";

import { cx } from "../../ui/cx";

export type StepState = "done" | "now" | "failed" | "later";
export interface Step { word: string; state: StepState }
const LOOK = { done: [CircleCheck, "text-passed"], now: [LoaderCircle, "animate-spin text-running motion-reduce:animate-none"],
               failed: [CircleX, "text-danger"], later: [CircleDashed, ""] } as const;
const SAID = { done: "done", now: "now", failed: "failed", later: "still to come" };

export function Steps({ steps }: { steps: Step[] }) {
  return (
    <ol className="grid gap-2" aria-label="Progress" aria-live="polite">
      {steps.map(({ word, state }) => {
        const [Icon, tone] = LOOK[state];
        return (
          <li key={word} className={cx("flex items-center gap-2", state === "now" && "font-semibold", state === "later" && "text-ink-3")}>
            <Icon aria-hidden className={cx("status-icon size-icon-s flex-none", tone)} />{word}<span className="sr-only">, {SAID[state]}</span>
          </li>
        );
      })}
    </ol>
  );
}
