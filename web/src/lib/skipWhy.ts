// What the node's answers did to a GitHub job's steps (M34.8, option C of
// design-system/m34/skipped-why.html; docs/design.md, Why a CI step was skipped). The node proves
// it (coordinator/skip_proof.py): each answer names the step that asked and the steps it skipped,
// by name and start second, only where shown. Nothing here guesses: an answer whose step is not in
// the log (or is there twice) stands above the list, and a step no answer names stays a plain
// "Skipped".

import type { CiStep } from "./cilog";
import type { SmartAnswer, StepRef } from "./smartTypes";

export interface SkipWhy {
  at: Map<number, SmartAnswer[]>;  // step index -> the answers asked there, oldest first
  loose: SmartAnswer[];            // answers whose step is not shown
  byAnswer: Set<number>;           // the indexes of the steps an answer skipped
}

const refKey = (name: string, at: number) => `${name}\n${Math.round(at)}`;

// Each step's index by name and start second; a step without a time, or one of two alike, has none.
function placesOf(steps: CiStep[]): Map<string, number> {
  const places = new Map<string, number>();
  const twice = new Set<string>();
  steps.forEach((step, index) => {
    if (step.startedAt === null) return;
    const key = refKey(step.name, step.startedAt);
    if (places.has(key)) twice.add(key);
    places.set(key, index);
  });
  twice.forEach((key) => places.delete(key));
  return places;
}

// The answers of a job laid out on its steps as the log shows them.
export function skipWhy(answers: SmartAnswer[] | undefined, steps: CiStep[]): SkipWhy {
  const places = placesOf(steps);
  const place = (ref: StepRef | null | undefined) =>
    ref ? places.get(refKey(ref.name, ref.started_at)) : undefined;
  const at = new Map<number, SmartAnswer[]>();
  const loose: SmartAnswer[] = [];
  const byAnswer = new Set<number>();
  for (const answer of answers ?? []) {
    const index = place(answer.asked_in);
    if (index === undefined) loose.push(answer);
    else at.set(index, [...(at.get(index) ?? []), answer]);
    if (!answer.passed) continue;
    for (const ref of answer.skipped ?? []) {
      const skipped = place(ref);
      if (skipped !== undefined && steps[skipped].result === "skipped") byAnswer.add(skipped);
    }
  }
  return { at, loose, byAnswer };
}

// A yes whose skips the node proved: the one the card's line and History's time saved go by.
export const provenSkip = (answers: SmartAnswer[] | undefined): SmartAnswer | null =>
  [...(answers ?? [])].reverse().find((answer) => answer.passed && (answer.skipped?.length ?? 0) > 0) ?? null;

// "Install, Test and Lint", "Install, Test and 3 more steps".
export function stepList(names: string[]): string {
  if (names.length <= 1) return names.join("");
  if (names.length <= 3) return `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  return `${names.slice(0, 2).join(", ")} and ${names.length - 2} more steps`;
}
