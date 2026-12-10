// An upgrade's steps on its card, as a waterfall (M32.3; the user's pick, option A of
// docs/design-system/upgrade-row-mockup.html): each step that started as a bar from where it
// started, as long as it took, on one scale; the steps still to come listed, grey, with no bar.
// The bars and the axis are the job page's (lib/timeline.ts, Waterfall.tsx). No percentage and no
// time left; the tick is where the step usually ends on this node (M32.4).

import { timeline, type StageRow } from "../../lib/timeline";
import { duration } from "../../lib/format";
import type { Job, JobDetail, Step, Usual } from "../../lib/types";
import { useAge, useHeard } from "../../state/live";
import { Row } from "../job/Waterfall";
import { UpgradeGap } from "./UpgradeGap";

// In the order they run (common/status.py UPGRADE_STEPS), in the words the page uses.
export const STEP_NAMES: Record<string, string> = {
  prepare: "Prepare", send: "Send", install: "Install", restart: "Restart services",
  trial: "60 s trial", gateway: "Gateway", programs: "Programs",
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

// While the page cannot hear the coordinator (M32.5) the steps are drawn as last heard: the open
// step's bar stops where it was, its mark stops turning, and only the card's clock runs.
export function UpgradeSteps({ job }: { job: Job }) {
  useAge();  // the open step's bar grows with the clock
  const heard = useHeard();
  const steps = withoutWait(job.upgrade_steps ?? []);
  const failed = steps.find((step) => step.exit_code)?.stage ?? null;
  const usual = job.upgrade_usual ?? null;
  const made = timeline({ ...job, steps, usual, failed_stage: failed } as JobDetail, heard ?? Date.now() / 1000);
  if (!made) return <UpgradeGap job={job} />;
  const seen = new Set(steps.map((step) => step.stage));
  const name = (stage: string) => STEP_NAMES[stage] ?? stage;
  const rows: StageRow[] = [
    ...made.rows.map((row) => ({ ...row, name: name(row.name), tip: `${name(row.name)}${row.tip.slice(row.name.length)}` })),
    // Still to come; the gateway only once heard, as an upgrade without its release has none.
    ...Object.keys(STEP_NAMES).filter((stage) => !seen.has(stage) && stage !== "gateway").map((stage): StageRow => ({
      name: name(stage), state: "queued", from: 0, length: 0, usualAt: null, took: "",
      tip: `${name(stage)}: not started`, extra: null,
    })),
  ];
  return (
    <div className="grid basis-full gap-2">
      <ol className="grid gap-1" aria-label="Steps">
        {rows.map((row) => <Row key={row.name} row={row} scale={made.scale} still={heard !== null} />)}
      </ol>
      <div className="stage text-xs text-ink-3" aria-hidden>
        <span />
        <div className="num flex justify-between">{made.axis.map((text, index) => <span key={index}>{text}</span>)}</div>
        <span />
      </div>
      <UsualLine usual={usual} />
      <UpgradeGap job={job} />
    </div>
  );
}

// What an upgrade usually takes on this node, and from how many; the tick on a step is where it
// usually ends. Never a percentage or a time left.
function UsualLine({ usual }: { usual: Usual | null }) {
  if (!usual?.job_s || !usual.runs) {
    return <p className="text-sm text-ink-2">No usual time yet: no earlier upgrade here reported its steps.</p>;
  }
  const from = usual.runs === 1 ? "from 1 upgrade" : `from ${usual.runs} upgrades`;
  return (
    <p className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-ink-2">
      <span>Usually about {duration(usual.job_s)} here, {from}</span>
      <span className="inline-flex items-center gap-2"><i className="block h-3 w-hair bg-ink-1" />Where the step usually ends</span>
    </p>
  );
}
