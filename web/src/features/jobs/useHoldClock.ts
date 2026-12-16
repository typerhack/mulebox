// A held card's clock (M33.15): it counts only while the page is visible and stops while the
// pointer or the keyboard focus is on the card, or its menu is open, so a card is never taken
// from under a hand. When the hand leaves, at least AFTER_MS is left. Wall time (Date.now), as
// the browser may slow timers in a background tab. What is left is kept in the card's Clock
// (state/ended.ts), so a card drawn again goes on where it was; its Guard answers the leave queue.

import { useEffect, useRef, type RefObject } from "react";

import { AFTER_MS } from "../../lib/ended";
import { guard, type Clock } from "../../state/ended";

// While the focus is in the card, how often to look whether it still is: a focused button the
// card no longer draws takes the focus with it and sends no event.
const FOCUS_CHECK_MS = 500;

// Where the focus goes when a card it is in must go: the next card's link (or the one before),
// else the lane itself, never the page.
function giveFocus(box: HTMLElement) {
  if (!box.contains(document.activeElement)) return;
  for (const next of [box.nextElementSibling, box.previousElementSibling]) {
    const target = next?.classList.contains("ended-leaving") ? null : next?.querySelector<HTMLElement>("a[href], button:not([disabled])");
    if (target) { target.focus(); return; }
  }
  const lane = box.closest<HTMLElement>("section");
  if (lane) { lane.tabIndex = -1; lane.focus(); }
}

export function useHoldClock(ref: RefObject<HTMLElement | null>, clock: Clock, ms: number, due: () => void) {
  const done = useRef(due);
  useEffect(() => { done.current = due; });
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    clock.left ??= ms;
    let started = 0, hovered = false;
    let timer: ReturnType<typeof setTimeout> | undefined, look: ReturnType<typeof setInterval> | undefined;
    const focused = () => box.contains(document.activeElement);
    const busy = () => hovered || focused() || document.hidden || Boolean(box.querySelector('[aria-expanded="true"]'));
    const stop = () => {
      if (timer === undefined) return;
      clearTimeout(timer); timer = undefined;
      clock.left = Math.max(1, (clock.left ?? 0) - (Date.now() - started));
    };
    const go = () => {
      if (timer !== undefined || hovered || focused() || document.hidden) return;
      started = Date.now();
      timer = setTimeout(() => {
        timer = undefined;
        if (busy()) { clock.left = AFTER_MS; go(); return; }  // its menu is open: not yet
        clock.left = 0;
        done.current();
      }, Math.max(0, clock.left ?? 0));
    };
    const back = () => { clock.left = Math.max(clock.left ?? 0, AFTER_MS); go(); };
    const unlook = () => { clearInterval(look); look = undefined; };
    const enter = () => { hovered = true; stop(); };
    const out = () => { hovered = false; back(); };
    const focusIn = () => {
      stop();
      if (look === undefined) look = setInterval(() => { if (!focused()) { unlook(); back(); } }, FOCUS_CHECK_MS);
    };
    const focusOut = (event: FocusEvent) => {
      if (box.contains(event.relatedTarget as Node | null)) return;
      unlook(); back();
    };
    const seen = () => (document.hidden ? stop() : go());
    const off = guard(clock.id, { busy, wait: () => { clock.left = AFTER_MS; if (focused()) focusIn(); go(); }, release: () => giveFocus(box) });
    box.addEventListener("pointerenter", enter);
    box.addEventListener("pointerleave", out);
    box.addEventListener("focusin", focusIn);
    box.addEventListener("focusout", focusOut);
    document.addEventListener("visibilitychange", seen);
    if (focused()) focusIn();
    else if (clock.left > 0) go();  // 0: its time is up and it waits for its turn to leave
    return () => {
      stop(); unlook(); off();
      box.removeEventListener("pointerenter", enter);
      box.removeEventListener("pointerleave", out);
      box.removeEventListener("focusin", focusIn);
      box.removeEventListener("focusout", focusOut);
      document.removeEventListener("visibilitychange", seen);
    };
  }, [ref, clock, ms]);
}
