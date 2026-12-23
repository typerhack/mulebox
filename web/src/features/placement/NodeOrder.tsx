// One system's nodes in the order its jobs try them (option A of docs/design-system/m27/
// placement.html): a row per node, moved by its handle or the three dots as a Docker mirrors list
// is, with the wait between two rows, in words, where it applies. A node in another place shows
// the projects it may run, and the first one after home says that the job leaves home there.

import { ChevronDown, ChevronUp, ChevronsUp, Ellipsis, Globe, GripVertical, House } from "lucide-react";

import { beforeWait, leavesHome, systemName, waitText, waitsFor, type Step } from "../../lib/placement";
import type { Machine } from "../../lib/types";
import { closeSettings } from "../../state/settings";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu, type MenuItem } from "../../ui/Menu";
import { moved, useReorder } from "../../ui/useReorder";
import { REMOTE_HREF } from "../header/RouteMark";
import { Slots } from "../machines/parts";

interface Props { system: string; steps: Step[]; machines: Machine[]; can: boolean; onChange: (steps: Step[]) => void }

function Wait({ steps, at, can, onWait }: { steps: Step[]; at: number; can: boolean; onWait: (seconds: number) => void }) {
  const { node, wait_s: wait } = steps[at];
  return (
    <li className="ord-then">
      <span>{beforeWait(steps, at)}</span>
      {can ? (
        <select value={wait} aria-label={`The wait before ${node}`} onChange={(event) => onWait(Number(event.target.value))}
          className="h-ctl-s rounded-m border border-line-strong bg-surface-1 px-2 text-sm text-ink-1 touch:h-ctl-touch">
          {waitsFor(wait).map((seconds) => <option key={seconds} value={seconds}>{waitText(seconds)}</option>)}
        </select>
      ) : <b className="font-medium text-ink-1">{waitText(wait)}</b>}
      {leavesHome(steps, at) && <span>it leaves home, through the relay</span>}
    </li>
  );
}

export function NodeOrder({ system, steps, machines, can, onChange }: Props) {
  const names = steps.map((step) => step.node);
  const by = new Map(steps.map((step) => [step.node, step]));
  const reorder = (list: string[]) => onChange(list.map((name) => by.get(name)!));
  const movable = can && steps.length > 1;
  const { held, shown, heard, listRef, grip } = useReorder(names, movable, reorder);
  const rows = shown.map((name) => by.get(name)!);
  const name = `${systemName(system)} jobs, tried from the top`;
  const items = (at: number): MenuItem[] => [
    ...(at > 0 ? [
      { id: "top", Icon: ChevronsUp, label: "Move to the top", hint: "Tried first", run: () => reorder(moved(names, at, 0)) },
      { id: "up", Icon: ChevronUp, label: "Move up", hint: `To ${at}`, run: () => reorder(moved(names, at, at - 1)) }] : []),
    ...(at < names.length - 1 ? [{ id: "down", Icon: ChevronDown, label: "Move down", hint: `To ${at + 2}`, run: () => reorder(moved(names, at, at + 1)) }] : []),
  ];
  return (
    <>
      <ol ref={listRef} className={cx("mir-list ord-list", held && !held.key && "dragging")} aria-label={name}>
        {rows.flatMap((step, i) => {
          const from = names.indexOf(step.node), isHeld = held !== null && held.from === from;
          const machine = machines.find((m) => m.name === step.node);
          const label = `${step.node}, ${i + 1} of ${rows.length} for ${systemName(system)} jobs`;
          const Place = step.far ? Globe : House;
          return [
            ...(i > 0 ? [<Wait key={`${step.node}-wait`} steps={rows} at={i} can={can && !held}
              onWait={(seconds) => onChange(steps.map((one) => (one.node === step.node ? { ...one, wait_s: seconds } : one)))} />] : []),
            <li key={step.node} data-row className={cx(isHeld && "held")}>
              {movable ? (
                <button type="button" className="mir-grip" aria-label={`Move ${label}. Space picks it up, then Up and Down move it.`} {...grip(from)}>
                  <GripVertical aria-hidden className="size-icon" />
                </button>
              ) : <span />}
              <span className="mir-n num">{i + 1}</span>
              <div className="ord-what">
                <span className="ord-line">
                  <code>{step.node}</code>
                  <span className="inline-flex items-center gap-1"><Place aria-hidden className="size-icon-s" />{step.far ? "In another place" : "Home"}</span>
                  {machine && step.online ? <Slots machine={machine} /> : <span>{step.online ? null : "Offline"}</span>}
                </span>
                {step.far && (
                  <span className="ord-line">
                    {step.projects?.length ? <>Only these projects: {step.projects.map((project) => <code key={project} className="ord-chip">{project}</code>)}</>
                      : "No project yet, so no job goes there."}
                    <a href={REMOTE_HREF} className="font-medium text-ink-1 underline" onClick={closeSettings}>Change</a>
                  </span>
                )}
                {step.far && steps.length === 1 && <span className="ord-line">The only {systemName(system)} node, so its jobs go there at once.</span>}
              </div>
              {movable && !held ? (
                <ActionMenu groups={[items(from)]} label={`Actions for ${label}`}>
                  <IconButton small label={`More for ${label}`} tip="Actions" aria-haspopup="menu"><Ellipsis aria-hidden className="size-icon" /></IconButton>
                </ActionMenu>
              ) : <span />}
            </li>,
          ];
        })}
      </ol>
      <p className="sr-only" role="status" aria-live="polite">{heard}</p>
    </>
  );
}
