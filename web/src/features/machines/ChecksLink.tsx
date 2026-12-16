// What a node's checks say, in a few words, with the way to them: the checks are not settings,
// so they stay on the Machines page, where a failing one has its fix and Check now. The link
// closes the Settings window it is read in.

import { checkRows, healthOf, isResting } from "../../lib/health";
import type { Machine } from "../../lib/types";
import { closeSettings } from "../../state/settings";

export function ChecksLink({ machine }: { machine: Machine }) {
  const rows = checkRows(healthOf(machine));
  const failing = rows.filter((row) => row.problem).length;
  const words = !rows.length ? "not reported" : isResting(machine) ? "resting"
    : failing ? `${failing} of ${rows.length} fail` : "every one passes";
  return (
    <span>
      {words},{" "}
      <a href={`#/machines`} onClick={closeSettings} className="font-medium text-ink-1 underline">on Machines</a>
    </span>
  );
}
