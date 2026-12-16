// Every check a node runs, with what it found (design-system/resting/, option C's list): on the
// Machines page, under the table, as checks are not settings (M33.11 moved the node's settings
// into the Settings window). A failing check shows its fix; each node has Check now.

import { CircleCheck, OctagonAlert } from "lucide-react";

import { clockTime } from "../../lib/format";
import { checkRows, healthOf, isResting, isSick, sentence } from "../../lib/health";
import type { Machine } from "../../lib/types";
import { WithCode } from "../../ui/Code";
import { cx } from "../../ui/cx";
import { Panel } from "../../ui/Panel";
import { Status } from "../../ui/Status";
import { CheckNow } from "./Health";

function Summary({ machine }: { machine: Machine }) {
  const health = healthOf(machine), rows = checkRows(health);
  const failing = rows.filter((row) => row.problem).length;
  if (!health) {
    return <p className="text-ink-2">{machine.state === "offline" ? `${machine.name} is offline; its checks show when it is back.`
      : `${machine.name} runs a mulebox older than 1.41, which does not check itself.`}</p>;
  }
  const since = Math.min(...health.problems.map((p) => p.since));
  return (
    <div className="grid gap-2">
      <p className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
        <strong className="font-semibold">{machine.name}</strong>
        {isResting(machine) ? <Status state="resting" word={`Resting since ${clockTime(since)}`} />
          : isSick(machine) ? <Status state="warning" word={`Holds back some jobs since ${clockTime(since)}`} />
          : <Status state="passed" word="Every check passes" />}
      </p>
      <p className="text-sm text-ink-2">
        {failing ? `${failing} of ${rows.length} checks ${failing === 1 ? "fails" : "fail"}. It checks again every minute until all pass, and takes jobs as soon as they do.`
          : "It checks itself every five minutes, at once when a job could not start, and when asked."}
      </p>
      <CheckNow machine={machine} />
    </div>
  );
}

function Checks({ machine }: { machine: Machine }) {
  const rows = checkRows(healthOf(machine));
  return (
    <div id={`checks-${machine.name}`} className="grid content-start gap-3">
      <Summary machine={machine} />
      {rows.length > 0 && (
        <ul aria-label={`The checks of ${machine.name}`} className="divide-y divide-line border-y border-line">
          {rows.map((row) => (
            <li key={row.check} className="flex items-start gap-3 py-2">
              {row.problem ? <OctagonAlert aria-hidden className="status-icon mt-px size-icon flex-none text-danger" />
                : <CircleCheck aria-hidden className="status-icon mt-px size-icon flex-none text-passed" />}
              <div className="grid min-w-0 gap-1">
                <p>
                  <strong className="font-semibold">{row.name}</strong>{" "}
                  <span className={cx("text-sm", row.problem ? "num" : "text-ink-2")}>
                    {row.problem ? `fails since ${clockTime(row.problem.since)}` : row.passes}
                  </span>
                </p>
                {row.problem && (
                  <p className="text-sm">
                    {sentence(row.problem.message)}{" "}
                    <span className="text-ink-2"><WithCode text={sentence(row.problem.fix)} /></span>
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function NodeChecks({ machines }: { machines: Machine[] }) {
  if (!machines.length) return null;
  return (
    <Panel title="Checks" label="The checks of every node" bodyClassName="grid gap-5 lg:grid-cols-2">
      {machines.map((machine) => <Checks key={machine.name} machine={machine} />)}
    </Panel>
  );
}
