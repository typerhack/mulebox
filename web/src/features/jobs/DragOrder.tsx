// Drag to reorder a machine's waiting line (M33.5, the user's pick: option A of
// docs/design-system/m33/drag-order.html). A handle at the row's left is the only thing grabbed,
// so the rest of the row stays a link and text, and a phone still scrolls. Held, the row floats
// where it would land and the others already stand in their new places; the start column shows
// what changes, a changed start in the accent with the old one beside it (StartBits.tsx). A row
// that is not boosted goes no higher than the boosted rows, and a rule under them says so. By
// keyboard the handle is a button: Space picks the row up, Up and Down move it, Space drops it,
// Escape puts it back; each step is read out. Dropped, it sends the same `up` or `down` the
// arrows send, as many times as places (lib/drag.ts).

import { GripVertical } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";

import { controlJob, getJson, problemText, tokenStore } from "../../lib/api";
import { arranged, floorOf, indexAt, movesTo, placeAt } from "../../lib/drag";
import { startView } from "../../lib/estimate";
import { jobName } from "../../lib/format";
import { useStore } from "../../lib/store";
import type { Estimate, Job } from "../../lib/types";
import { say } from "../../state/notices";
import { cx } from "../../ui/cx";

interface Held { id: string; index: number; from: number; key: boolean; tried: boolean }
interface DragLine {
  held: Held | null;
  preview: Record<string, Estimate> | null;
  floor: number;
  busy: string | null;
  grab: (job: Job, event: PointerEvent<HTMLButtonElement>) => void;
  key: (job: Job, event: KeyboardEvent<HTMLButtonElement>) => void;
}
const DragContext = createContext<DragLine | null>(null);
export const useDrag = () => useContext(DragContext);

const PREVIEW_AFTER_MS = 120;

export function useDragLine(rows: Job[], listRef: React.RefObject<HTMLOListElement | null>) {
  const [held, setHeld] = useState<Held | null>(null);
  const [preview, setPreview] = useState<Record<string, Estimate> | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [heard, setHeard] = useState("");
  const middles = useRef<number[]>([]);
  const asked = useRef(0);
  const floor = held ? floorOf(rows, held.id) : 0;
  const shown = held ? arranged(rows, held.id, held.index) : rows;

  // What the line would be with the held row where it is now, asked of the node.
  useEffect(() => {
    if (!held) { asked.current += 1; setPreview(null); return undefined; }  // a late answer is dropped
    const row = rows.find((j) => j.job_id === held.id);
    const place = placeAt(rows, held.id, held.index) ?? row?.position;
    if (!place) return undefined;
    const ask = (asked.current += 1);
    const timer = setTimeout(() => {
      getJson<{ estimates: Record<string, Estimate> }>(`/api/queue/preview?job=${encodeURIComponent(held.id)}&place=${place}`)
        .then((found) => { if (ask === asked.current) setPreview(found.estimates); })
        .catch(() => { if (ask === asked.current) setPreview(null); });
    }, PREVIEW_AFTER_MS);
    return () => clearTimeout(timer);
  }, [held, rows]);

  const where = useCallback((id: string, index: number) => {
    const row = rows.find((j) => j.job_id === id);
    const at = placeAt(rows, id, index) ?? row?.position;
    return row ? `${jobName(row)}, place ${at}` : "";
  }, [rows]);

  const drop = useCallback(async (now: Held) => {
    setHeld(null);
    const row = rows.find((j) => j.job_id === now.id);
    const place = placeAt(rows, now.id, now.index);
    const moves = row?.position && place ? movesTo(row.position, place) : null;
    if (!row || !moves) { setHeard("Put back where it was."); return; }
    const start = preview?.[row.job_id];
    setBusy(row.job_id);
    let done = 0;
    try {
      for (; done < moves.count; done += 1) await controlJob(row.job_id, moves.action);
      const view = startView(start, Date.now() / 1000);
      const when = view?.figure ? (view.figure === "now" ? "It starts now" : view.freeing ? "It starts when free" : `It starts in about ${view.figure}`) : null;
      say({ head: `Moved ${jobName(row)} to #${place}`, rest: when ? `${when}. Moved by hand.` : "Moved by hand." });
      setHeard(`Dropped at place ${place}.`);
    } catch (failure) {
      const part = done ? `Moved ${done} of ${moves.count} places ${moves.action}, then stopped: ` : "";
      say({ head: done ? `Moved part way: ${jobName(row)}` : `Not moved: ${jobName(row)}`, rest: `${part}${problemText(failure)}` });
    } finally {
      setBusy(null);
    }
  }, [rows, preview]);

  // The pointer's release calls the drop of the latest render: the queue may have changed, and a
  // preview may have come, while the row was held.
  const dropRef = useRef(drop);
  dropRef.current = drop;

  const grab = useCallback((job: Job, event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    const from = rows.findIndex((j) => j.job_id === job.job_id);
    if (from < 0) return;
    event.preventDefault();
    const pointer = event.pointerId;
    // Middles in page coordinates, so a page scrolled during the drag still points right. Rows
    // only (a hold's row too), the boosted rule is not one.
    const boxes = [...(listRef.current?.querySelectorAll(":scope > li:not(.boost-rule)") ?? [])] as HTMLElement[];
    middles.current = boxes.filter((_, i) => i !== from).map((box) => {
      const rect = box.getBoundingClientRect();
      return rect.top + window.scrollY + rect.height / 2;
    });
    const low = floorOf(rows, job.job_id);
    let now: Held = { id: job.job_id, index: from, from, key: false, tried: false };
    setHeld(now);
    // On the window, not the handle: the rows move under the pointer as it drags, and the handle
    // with them, so a capture on it could be lost and leave the row held.
    const move = (e: globalThis.PointerEvent) => {
      if (e.pointerId !== pointer) return;
      const index = indexAt(e.clientY + window.scrollY, middles.current);
      now = { ...now, index: Math.max(index, low), tried: index < low };
      setHeld(now);
    };
    const end = (e: globalThis.PointerEvent) => {
      if (e.pointerId !== pointer) return;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      if (e.type === "pointercancel") { setHeld(null); return; }
      void dropRef.current(now);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  }, [rows, listRef]);

  const key = useCallback((job: Job, event: KeyboardEvent<HTMLButtonElement>) => {
    const from = rows.findIndex((j) => j.job_id === job.job_id);
    const mine = held?.id === job.job_id ? held : null;
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      if (mine) void drop(mine);
      else if (from >= 0) {
        setHeld({ id: job.job_id, index: from, from, key: true, tried: false });
        setHeard(`Picked up ${where(job.job_id, from)}. Up and Down move it, Space drops it, Escape puts it back.`);
      }
    } else if (mine && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      const low = floorOf(rows, job.job_id);
      const wanted = mine.index + (event.key === "ArrowUp" ? -1 : 1);
      const index = Math.min(Math.max(wanted, low), rows.length - 1);
      setHeld({ ...mine, index, tried: wanted < low });
      setHeard(wanted < low ? "Boosted jobs go first: it goes no higher." : where(job.job_id, index));
    } else if (mine && event.key === "Escape") {
      event.preventDefault();
      setHeld(null);
      setHeard("Put back where it was.");
    }
  }, [rows, held, drop, where]);

  return { shown, line: { held, preview, floor, busy, grab, key } as DragLine, heard };
}

export function DragProvider({ line, children }: { line: DragLine; children: ReactNode }) {
  return <DragContext.Provider value={line}>{children}</DragContext.Provider>;
}

// The handle: only where the page has controls and the row can move.
export function DragHandle({ job }: { job: Job }) {
  const drag = useDrag();
  const token = useStore(tokenStore);
  if (!drag || !token || !job.position || job.cancel_requested) return null;
  const held = drag.held?.id === job.job_id;
  return (
    <button type="button" aria-label={`Drag ${jobName(job)} to its place in line`} aria-pressed={held}
      disabled={drag.busy !== null}
      onPointerDown={(event) => drag.grab(job, event)} onKeyDown={(event) => drag.key(job, event)}
      className={cx("drag-handle inline-grid size-ctl-s touch:size-ctl-touch place-items-center rounded-s text-ink-3",
                    "hover:bg-surface-3 hover:text-ink-1 off:text-ink-3", held && "text-ink-1")}>
      <GripVertical aria-hidden className="size-icon" />
    </button>
  );
}

// Under the boosted rows while a row is held: why it goes no higher.
export function BoostRule({ tried }: { tried: boolean }) {
  return (
    <li role="presentation" className={cx("boost-rule text-xs", tried ? "text-ink-1" : "text-ink-2")}>
      <span>{tried ? "Boosted jobs go first: it goes no higher" : "Boosted jobs go first"}</span>
    </li>
  );
}
