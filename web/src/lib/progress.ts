// How far a running job is, in the dashboard's words (docs/design.md, Progress; the owner's pick
// in docs/design-system/progress/combined.html). The coordinator gives the figure and where it
// came from (coordinator/progress.py); this says it: the number on the bar, whether it is
// counted or an estimate, the line under it, and the job's stages as done, now and next.

import { duration } from "./format";
import type { JobDetail, Progress } from "./types";

const NAMES: Record<string, string> = {
  pytest: "pytest", playwright: "Playwright", cargo: "cargo", go: "go test", xctest: "XCTest",
  vitest: "vitest", phpunit: "PHPUnit", dots: "the runner's dots",
};
const nameOf = (runner: string | null | undefined) => NAMES[runner ?? ""] ?? runner ?? "its runner";

export interface ProgressView {
  value: number;      // what the bar fills to: the whole job where known, else the source's figure
  exact: boolean;     // the runner's own count, alone: no "about", a solid fill
  whole: boolean;     // the value is the whole job's
  figure: string;     // "45%" or "about 58%"
  source: string;     // where the figure came from, one line
  byStage: boolean;   // the figure comes from the stages' usual lengths, not a count of tests
}

// Counted: the runner's own count of the whole run, with no stage history mixed in. Cargo's
// count is of the tests its binaries announced so far, and more may follow, so it is not.
const counted = (p: Progress) => p.source === "counter" && p.runner !== "cargo" && (p.whole ?? null) === null;

// A GitHub job's figure, by its steps (common/ci_progress.py): always the whole job, an estimate.
function saidOfSteps(p: Progress): string {
  const at = `step ${p.step} of ${p.steps}`;
  if (p.source === "steps") return `estimate: ${at}, counting the steps the job lists; fewer than 3 passed runs to time them by`;
  const here = p.stage ? `, ${p.stage}` : "";
  const runs = p.runs ? ` over ${p.runs} runs` : "";
  const counted = p.runner ? `, inside it by ${nameOf(p.runner)}'s count` : "";
  return `estimate: ${at}${here}, against the usual length of each step${runs}${counted}`;
}

export const bySteps = (p: Progress) => typeof p.step === "number" && typeof p.steps === "number";

function said(p: Progress): string {
  if (bySteps(p)) return saidOfSteps(p);
  const name = nameOf(p.runner);
  const known = typeof p.done === "number" && typeof p.total === "number";
  if (p.source === "counter" && p.runner === "cargo" && known) {
    return `about ${p.pct}%, ${p.done} of the ${p.total} tests announced so far; more may follow`;
  }
  if (p.source === "counter") {
    return known && p.runner !== "pytest" ? `${p.done} of ${p.total} tests, by ${name}'s own count` : `${p.pct}% by ${name}'s own count`;
  }
  if (p.source === "tests" && known) return `about ${p.pct}%, ${p.done} tests so far of the ${p.total} its last pass ran`;
  if (p.source === "stages") {
    const where = p.stage ? `in ${p.stage}` : "by stage";
    const runs = p.runs ? ` over ${p.runs} runs` : "";
    return `estimate: ${where}, against the usual length of each stage${runs}`;
  }
  return p.text;
}

// Tests counted with nothing to measure them against (common/progress.py, `count`): a
// `mulebox run` command is new each time, so it has no last pass and no usual length. The
// count is said, never turned into a percentage (M33.10).
export interface CountView {
  done: number;
  runner: string;  // the runner's name as people know it
  line: string;    // the whole sentence, for the card
}

export function countView(p: Progress | null | undefined): CountView | null {
  if (!p || p.source !== "count" || typeof p.done !== "number" || p.done <= 0) return null;
  const runner = nameOf(p.runner);
  const tests = p.done === 1 ? "1 test" : `${p.done} tests`;
  // A runner's dots, one per test that passed (PHPUnit, Pest, pytest; M33.13): what they mean.
  if (p.runner === "dots") return { done: p.done, runner, line: `About ${tests} passed so far, counted from the runner's dots` };
  return { done: p.done, runner, line: `${tests} so far by ${runner}, nothing earlier to measure against` };
}

// `stage`: the stage the job is in now, from its card or its page.
export function progressView(p: Progress | null | undefined, stage?: string | null): ProgressView | null {
  if (!p || typeof p.pct !== "number") return null;
  const whole = typeof p.whole === "number";
  const value = whole ? (p.whole as number) : p.pct;
  const exact = counted(p);
  const here = p.stage ?? stage;
  const line = said(p);
  const prefixed = whole && here && p.source !== "stages" && !bySteps(p) && line !== p.text ? `${here}: ${line}` : line;
  return {
    value, exact, whole, figure: `${exact ? "" : "about "}${value}%`, source: prefixed,
    byStage: p.source === "stages" || p.source === "steps",
  };
}

export type StepState = "done" | "now" | "next";
export interface StepRow {
  name: string;
  state: StepState;
  took: string | null;     // "1m 42s" for a done stage, "47s so far" for the current one
  usual: string | null;    // its usual length over past runs
  tip: string;             // both in one line, for the step's tooltip
}

// The stage a running job is in: its card's word for it where given, else its last open row.
export function currentStage(job: JobDetail, live?: string | null): string | null {
  if (live) return live;
  const steps = job.steps ?? [];
  const last = steps[steps.length - 1];
  return last && last.finished_at === null ? last.stage : null;
}

function tipOf(state: StepState, took: string | null, usual: string | null): string {
  const usually = usual ? `usually ${usual}` : "";
  if (state === "next" || !took) return usually || (state === "next" ? "not started" : "no time yet");
  const own = state === "now" ? took : `took ${took}`;
  return usually ? `${own}, ${usually}` : own;
}

// Every stage of the job in order, from its usual lengths (the stages past runs went through),
// else from the rows it has so far. A stage it finished is done, the one it is in is now; each
// with the time it took or has taken (`now`, epoch seconds) and its usual length.
export function stepsOf(job: JobDetail, current: string | null, now: number): StepRow[] {
  const rows = job.steps ?? [];
  const lengths = job.usual?.stages ?? {};
  const usual = Object.keys(lengths);
  const names = usual.length ? [...usual] : [...new Set(rows.map((row) => row.stage))];
  if (current && !names.includes(current)) names.push(current);
  const finished = new Set(rows.filter((row) => row.finished_at !== null).map((row) => row.stage));
  const at = current ? names.indexOf(current) : -1;
  return names.map((name, index): StepRow => {
    const state: StepState = name === current ? "now"
      : finished.has(name) || (at >= 0 && index < at) ? "done" : "next";
    const row = rows.filter((r) => r.stage === name).at(-1);
    const took = !row || state === "next" ? null
      : state === "now" ? `${duration(now - row.started_at)} so far`
      : row.finished_at !== null ? duration(row.finished_at - row.started_at) : null;
    const usualText = typeof lengths[name] === "number" ? duration(lengths[name]) : null;
    return { name, state, took, usual: usualText, tip: tipOf(state, took, usualText) };
  });
}
