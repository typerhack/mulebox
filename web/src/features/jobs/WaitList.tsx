// A line of waiting jobs. A long one shows its first few rows and a control that opens the
// rest in place; the rows keep their real positions either way. The list is a container, so
// a row folds by the width it really has (styles/components.css, `.wait-row`). With room, the
// rows share one grid: its kind (M33.14), when each job starts (M16.13), how long it usually runs and how long it has waited stand in
// columns of their own, under headings, so the costs compare down the line (M33.1, option A of
// design-system/m33/usual-time.html; styles/order.css, `.wait-list`). A row is dragged to its
// place by its handle (DragOrder.tsx, M33.5).

import { ChevronDown, ChevronUp } from "lucide-react";
import { Fragment, useId, useRef, useState } from "react";

import { WAIT_SHOWN, shownWaiting } from "../../lib/lanes";
import type { Job } from "../../lib/types";
import { Button } from "../../ui/Button";
import { BoostRule, DragProvider, useDragLine } from "./DragOrder";
import { WaitRow } from "./WaitRow";

interface Props { jobs: Job[]; total: number; machineCount: number | null; label: string }

export function WaitList({ jobs, total, machineCount, label }: Props) {
  const [all, setAll] = useState(false);
  const id = useId();
  const listRef = useRef<HTMLOListElement>(null);
  const { rows, long } = shownWaiting(jobs, all);
  const { shown, line, heard } = useDragLine(rows, listRef);
  if (!jobs.length) return null;
  const held = line.held;
  const Icon = all ? ChevronUp : ChevronDown;
  return (
    <div className="@container grid min-w-0 justify-items-start gap-2">
      <div className="wait-list w-full border-t border-line">
        <div aria-hidden className="wait-heads"><span>Kind</span><span>Starts in about</span><span>Usually runs</span><span>Waited</span><span /></div>
        <DragProvider line={line}>
          <ol ref={listRef} id={id} aria-label={label} className={held ? "dragging" : undefined}>
            {shown.map((job, index) => (
              <Fragment key={job.job_id}>
                {held && line.floor > 0 && index === line.floor && <BoostRule tried={held.tried} />}
                <WaitRow job={job} total={total} machineCount={machineCount} />
              </Fragment>
            ))}
          </ol>
        </DragProvider>
        <p aria-live="assertive" className="sr-only">{heard}</p>
      </div>
      {long && (
        <Button aria-expanded={all} aria-controls={id} onClick={() => setAll(!all)}>
          <Icon aria-hidden className="size-icon" />
          {all ? `Show the first ${WAIT_SHOWN}` : `Show all waiting (${jobs.length})`}
        </Button>
      )}
    </div>
  );
}
