// One list of image sources, tried from the top (option B of docs/design-system/m16/mirrors.html):
// the list's own sources with a handle and the three dots, then, for a project, a divider and
// what follows from every node's list, locked, so the list is exactly the order a job uses. The
// handle drags a row among the own sources, the row held where it will land and the numbers
// already those it would get; by keyboard the handle is a button: Space picks the row up, Up and
// Down move it, Space drops it, Escape puts it back, each step read out (as the waiting list,
// M33.5). Every move is an edit that waits for the window's Save. A hold ends when the list it
// started from changes under it (a read brought another viewer's change) and when the handle
// loses the focus, so a row is never dropped into a list it was not picked from.

import { ChevronDown, ChevronUp, ChevronsUp, Ellipsis, GripVertical, Lock, X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState, type FocusEvent, type KeyboardEvent, type PointerEvent } from "react";

import { indexAt } from "../../lib/drag";
import { HUB, kindOf, listName } from "../../lib/mirrors";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu, type MenuItem } from "../../ui/Menu";

interface Held { from: number; index: number; key: boolean; start: string }

// The list with the item at `from` put at `to`.
export const moved = (list: string[], from: number, to: number) => {
  const rest = list.filter((_, i) => i !== from);
  rest.splice(Math.min(Math.max(to, 0), rest.length), 0, list[from]);
  return rest;
};

interface Props {
  part: string;               // NODE_PART or a project
  own: string[];
  inherited: string[];        // a project's: every node's entries its list does not name
  can: boolean;               // this page has controls
  onChange: (list: string[]) => void;
}

export function SourceList({ part, own, inherited, can, onChange }: Props) {
  const [hold, setHeld] = useState<Held | null>(null);
  const [heard, setHeard] = useState("");
  const listRef = useRef<HTMLOListElement>(null);
  const now = own.join(" ");
  const nowRef = useRef(now);
  nowRef.current = now;
  const held = hold && hold.start === now ? hold : null;  // a list changed under a hold ends it
  const shown = held ? moved(own, held.from, held.index) : own;
  useEffect(() => {
    if (hold && hold.start !== now) { setHeld(null); setHeard("The list changed meanwhile; the row was put back."); }
  }, [hold, now]);
  // A row moved by keyboard keeps the focus on its handle, wherever the list put it.
  useLayoutEffect(() => {
    if (!held?.key) return;
    const grip = listRef.current?.querySelector<HTMLElement>(`[data-source="${CSS.escape(own[held.from] ?? "")}"]`);
    if (grip && document.activeElement !== grip) grip.focus();
  }, [held, own]);
  const total = own.length + inherited.length;
  const name = listName(part);
  const node = part === "*";
  const label = (source: string, at: number) => `${source}, ${at} of ${total} in ${name}`;

  const grab = (from: number, event: PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0 || !can) return;
    event.preventDefault();
    const pointer = event.pointerId;
    const boxes = [...(listRef.current?.querySelectorAll(":scope > li[data-own]") ?? [])] as HTMLElement[];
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
      if (e.type !== "pointercancel" && at.index !== at.from && nowRef.current === at.start) onChange(moved(own, at.from, at.index));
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
        if (mine.index !== mine.from) onChange(moved(own, mine.from, mine.index));
        setHeard(mine.index !== mine.from ? `Dropped at ${mine.index + 1}. Save keeps it.` : "Put back where it was.");
      } else {
        setHeld({ from, index: from, key: true, start: now });
        setHeard(`Picked up ${own[from]}, at ${from + 1}. Up and Down move it, Space drops it, Escape puts it back.`);
      }
    } else if (mine && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
      event.preventDefault();
      const index = Math.min(Math.max(mine.index + (event.key === "ArrowUp" ? -1 : 1), 0), own.length - 1);
      setHeld({ ...mine, index });
      setHeard(`${own[from]}, at ${index + 1}`);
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

  const items = (at: number): MenuItem[] => {
    const found: MenuItem[] = [];
    if (at > 0) {
      found.push({ id: "top", Icon: ChevronsUp, label: "Move to the top", hint: "Tried first", run: () => onChange(moved(own, at, 0)) });
      found.push({ id: "up", Icon: ChevronUp, label: "Move up", hint: `To ${at}`, run: () => onChange(moved(own, at, at - 1)) });
    }
    if (at < own.length - 1) found.push({ id: "down", Icon: ChevronDown, label: "Move down", hint: `To ${at + 2}`, run: () => onChange(moved(own, at, at + 1)) });
    return found;
  };
  const remove = (source: string, at: number): MenuItem[] => {
    if (node && own.length === 1) return [];  // every node's list keeps one source at least
    const rest = own.filter((_, i) => i !== at);
    const hub = node && source === HUB;
    return [{ id: "remove", Icon: X, label: "Remove from this list", run: () => onChange(rest), danger: hub,
              hint: node ? "Every node's jobs stop trying it" : part !== "*" && !rest.length ? `${part} then uses every node's list` : "Its jobs stop trying it here",
              ...(hub ? { ask: { words: "Remove Docker Hub? Jobs will then pull only from your mirrors, never from Docker Hub.", keep: "Keep Docker Hub", go: "Remove Docker Hub" } } : {}) }];
  };

  const then = inherited.length > 0;
  return (
    <>
      <ol ref={listRef} className={cx("mir-list", held && !held.key && "dragging")} aria-label={`${name}, tried from the top`}>
        {shown.map((source, i) => {
          const from = own.indexOf(source);
          const isHeld = held !== null && held.from === from;
          return (
            <li key={source} data-own className={cx(isHeld && "held")}>
              {can ? (
                <button type="button" className="mir-grip" aria-pressed={isHeld} aria-label={`Move ${label(source, i + 1)}. Space picks it up, then Up and Down move it.`}
                  data-source={source} onPointerDown={(event) => grab(from, event)} onKeyDown={(event) => key(from, event)} onBlur={blur}>
                  <GripVertical aria-hidden className="size-icon" />
                </button>
              ) : <span />}
              <span className="mir-n num">{i + 1}</span>
              <span className="mir-what"><code>{source}</code><small>{kindOf(source)}</small></span>
              {can && !held ? (
                <ActionMenu groups={[items(from), remove(source, from)]} label={`Actions for ${label(source, i + 1)}`}>
                  <IconButton small label={`More for ${label(source, i + 1)}`} tip="Actions" aria-haspopup="menu"><Ellipsis aria-hidden className="size-icon" /></IconButton>
                </ActionMenu>
              ) : <span />}
            </li>
          );
        })}
        {then && <li className="mir-then">{own.length ? "Then every node's list, what is not named above" : "Every node's list, as nothing is named here yet"}</li>}
        {inherited.map((source, i) => (
          <li key={`node-${source}`} className="inh">
            <span className="mir-lock" title="From every node's list"><Lock role="img" aria-label="From every node's list" className="size-icon-s" /></span>
            <span className="mir-n num">{own.length + i + 1}</span>
            <span className="mir-what"><code>{source}</code><small>{kindOf(source)}</small></span>
            <span />
          </li>
        ))}
      </ol>
      <p className="sr-only" role="status" aria-live="polite">{heard}</p>
      {held && !held.key && own.length > 1 && then && <p className="text-sm text-ink-2">A held row moves among this list's own sources; what follows from every node's list is changed there.</p>}
    </>
  );
}
