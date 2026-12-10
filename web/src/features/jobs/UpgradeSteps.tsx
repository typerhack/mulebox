// An upgrade's steps on its card, as a waterfall (M32.3; the user's pick, option A of
// docs/design-system/upgrade-row-mockup.html): each step that started as a bar from where it
// started, as long as it took, on one scale; the steps still to come listed, grey, with no bar.
// The bars and the axis are the job page's (lib/timeline.ts, Waterfall.tsx). No percentage and no
// time left: the usual length of each step comes with M32.4.

import { timeline, type StageRow } from "../../lib/timeline";
import type { Job, JobDetail, Step } from "../../lib/types";
import { useAge } from "../../state/live";
import { Row } from "../job/Waterfall";

// In the order they run (common/status.py UPGRADE_STEPS), in the words the page uses.
export const STEP_NAMES: Record<string, string> = {
  prepare: "Prepare", send: "Send", install: "Install", restart: "Restart services",
  trial: "60 s trial", programs: "Programs",
};

// The time the row waited for its turn, between send and install, taken out: waiting depends on
// the jobs ahead and is kept apart (design.md, An upgrade you can watch), so the steps keep
// their room on the scale.
export function withoutWait(steps: Step[]): Step[] {
  const sent = steps.find((step) => step.stage === "send")?.finished_at;
  const first = steps.find((step) => !["prepare", "send"].includes(step.stage));
  const wait = sent && first ? Math.max(0, first.started_at - sent) : 0;
  if (!wait) return steps;
  // The dev machine's steps move up to the turn; the node's keep their times, as the open one
  // is measured against the clock.
  return steps.map((step) => (["prepare", "send"].includes(step.stage)
    ? { ...step, started_at: step.started_at + wait, finished_at: step.finished_at === null ? null : step.finished_at + wait }
    : step));
}

export function UpgradeSteps({ job }: { job: Job }) {
  useAge();  // the open step's bar grows with the clock
  const steps = withoutWait(job.upgrade_steps ?? []);
  const failed = steps.find((step) => step.exit_code)?.stage ?? null;
  const made = timeline({ ...job, steps, usual: null, failed_stage: failed } as JobDetail, Date.now() / 1000);
  if (!made) return null;
  const seen = new Set(steps.map((step) => step.stage));
  const name = (stage: string) => STEP_NAMES[stage] ?? stage;
  const rows: StageRow[] = [
    ...made.rows.map((row) => ({ ...row, name: name(row.name), tip: `${name(row.name)}${row.tip.slice(row.name.length)}` })),
    ...Object.keys(STEP_NAMES).filter((stage) => !seen.has(stage)).map((stage): StageRow => ({
      name: name(stage), state: "queued", from: 0, length: 0, usualAt: null, took: "",
      tip: `${name(stage)}: not started`, extra: null,
    })),
  ];
  return (
    <div className="grid basis-full gap-2">
      <ol className="grid gap-1" aria-label="Steps">
        {rows.map((row) => <Row key={row.name} row={row} scale={made.scale} />)}
      </ol>
      <div className="stage text-xs text-ink-3" aria-hidden>
        <span />
        <div className="num flex justify-between">{made.axis.map((text, index) => <span key={index}>{text}</span>)}</div>
        <span />
      </div>
    </div>
  );
}
