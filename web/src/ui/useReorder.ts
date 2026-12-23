// Reordering a list by its handles (a Docker mirrors list, the order of nodes): the handle drags a
// row, held where it will land; by keyboard the handle is a button: Space picks the row up, Up and
// Down move it, Space drops it, Escape puts it back, each step read out (`heard`). A hold ends when
// the list it started from changes under it and when the handle loses the focus, so a row is never
// dropped into a list it was not picked from. Rows are found by `data-row` on the list's own <li>s;
// lines between them are left out. Names are unique within a list.

import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent } from "react";

import { indexAt } from "../lib/drag";

export interface Held { from: number; index: number; key: boolean; start: string }

// The list with the item at `from` put at `to`.
export const moved = (list: string[], from: number, to: number) => {
  const rest = list.filter((_, i) => i !== from);
  rest.splice(Math.min(Math.max(to, 0), rest.length), 0, list[from]);
  return rest;
};

export function useReorder(names: string[], can: boolean, onChange: (names: string[]) => void) {
  const [hold, setHeld] = useState<Held | null>(null);
  const [heard, setHeard] = useState("");
  const listRef = useRef<HTMLOListElement>(null);
  const now = names.join(" ");
  const nowRef = useRef(now);
  nowRef.current = now;
  const held = hold && hold.start === now ? hold : null;  // a list changed under a hold ends it
  const shown = held ? moved(names, held.from, held.index) : names;
  useEffect(() => {
    if (hold && hold.start !== now) { setHeld(null); setHeard("The list changed meanwhile; the row was put back."); }
  }, [hold, now]);
  // A row moved by keyboard keeps the focus on its handle, wherever the list put it.
  useLayoutEffect(() => {
    if (!held?.key) return;
    const grip = listRef.current?.querySelector<HTMLElement>(`[data-grip="${CSS.escape(names[held.from] ?? "")}"]`);
    if (grip && document.activeElement !== grip) grip.focus();
  }, [held, names]);

  const grab = (from: number, event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0 || !can) return;
    event.preventDefault();
    const pointer = event.pointerId;
    const boxes = [...(listRef.current?.querySelectorAll(":scope > li[data-row]") ?? [])] as HTMLElement[];
    const middles = boxes.filter((_, i) => i !== from).map((box) => {
      const rect = box.getBoundingClientRect();
      return rect.top + window.scrollY + rect.height / 2;
    });
    let at: Held = { from, index: from, key: false, start: now };
    setHeld(at);
    const move = (e: globalThis.PointerEvent) => {
      if (e.pointerId !== pointer) return;
      at = { ...at, index: indexAt(e.clientY + window.scrollY, middles) };
      setHeld(at);
    };
    const end = (e: globalThis.PointerEvent) => {
      if (e.pointerId !== pointer) return;
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
      setHeld(null);
      if (e.type !== "pointercancel" && at.index !== at.from && nowRef.current === at.start) onChange(moved(names, at.from, at.index));
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", end);
    window.addEventListener("pointercancel", end);
  };

  const key = (from: number, event: KeyboardEvent<HTMLButtonElement>) => {
    const mine = held?.key && held.from === from ? held : null;
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      if (mine) {
        setHeld(null);
        if (mine.index !== mine.from) onChange(moved(names, mine.from, mine.index));
        setHeard(mine.index !== mine.from ? `Dropped at ${mine.index + 1}. Save keeps it.` : "Put back where it was.");
      } else {
        setHeld({ from, index: from, key: true, start: now });
        setHeard(`Picked up ${names[from]}, at ${from + 1}. Up and Down move it, Space drops it, Escape puts it back.`);
      }
    } else if (mine && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      const index = Math.min(Math.max(mine.index + (event.key === "ArrowUp" ? -1 : 1), 0), names.length - 1);
      setHeld({ ...mine, index });
      setHeard(`${names[from]}, at ${index + 1}`);
    } else if (mine && (event.key === "Escape" || event.key === "Tab")) {
      if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); }
      setHeld(null);
      setHeard("Put back where it was.");
    }
  };

  // Focus gone elsewhere (a click, Tab from a screen reader) ends a keyboard hold; a blur while
  // the list moves the handle is followed by the focus coming back, so it is checked a moment on.
  const blur = (event: FocusEvent<HTMLButtonElement>) => {
    const grip = event.currentTarget;
    setTimeout(() => {
      if (document.activeElement === grip) return;
      setHeld((current) => (current?.key ? null : current));
    }, 0);
  };

  // What a row's handle takes, for the item at `from` of the list as it is stored.
  const grip = (from: number) => ({
    "data-grip": names[from], "aria-pressed": held !== null && held.from === from,
    onPointerDown: (event: PointerEvent<HTMLButtonElement>) => grab(from, event),
    onKeyDown: (event: KeyboardEvent<HTMLButtonElement>) => key(from, event), onBlur: blur,
  });
  return { held, shown, heard, listRef, grip };
}
