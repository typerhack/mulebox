// A window: centred, the page dimmed behind it (design-system.md, Floating surfaces). Dialog
// semantics, Escape and a close button; focus moves in on open, stays inside while it is
// open, and goes back to what opened it on close. The page under it cannot be reached.
//
// Made here and not with Radix's Dialog, whose modal layer locks scrolling through a <style>
// element the page's security policy refuses (web/README.md).

import { X } from "lucide-react";
import { useEffect, useId, useRef, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";

import { IconButton } from "./Button";
import { cx } from "./cx";

const CAN_FOCUS = "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled)";

interface Props {
  title: ReactNode;
  icon?: ReactNode;
  note?: ReactNode;       // one line under the title
  tools?: ReactNode;      // beside the title, before Close (the Settings window's search)
  foot?: ReactNode;
  ground?: boolean;       // the body holds panels: it takes the page's colour, as under the top row
  top?: boolean;          // on a phone, held to the top, so its head stays put as its body changes
  bare?: boolean;         // the body lays itself out to the window's edges (the Settings window's list and pane)
  wide?: boolean;         // `--window-wide`: the Settings window, its list beside a pane of a window's width
  opener?: RefObject<HTMLElement | null>;  // what gets the focus back; else what had it (a click does not focus a button in every browser)
  onClose: () => void;
  children: ReactNode;
}

export function Window({ title, icon, note, tools, foot, ground, top, bare, wide, opener, onClose, children }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  useEffect(() => {
    const back = opener?.current ?? (document.activeElement as HTMLElement | null);
    const page = document.getElementById("root");
    const scroll = document.body.style.overflow;
    page?.setAttribute("inert", "");
    document.body.style.overflow = "hidden";
    box.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      const within = box.current;
      if (!within) return;
      if (event.key === "Escape" && !event.defaultPrevented) {
        event.preventDefault();
        close.current();
      } else if (event.key === "Tab") {
        const stops = [...within.querySelectorAll<HTMLElement>(CAN_FOCUS)].filter((stop) => stop.tabIndex >= 0);
        const first = stops[0], last = stops[stops.length - 1], at = document.activeElement;
        if (!first) event.preventDefault();
        else if (!within.contains(at) || at === within) { event.preventDefault(); (event.shiftKey ? last : first).focus(); }
        else if (event.shiftKey && at === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && at === last) { event.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = scroll;
      page?.removeAttribute("inert");
      // What opened it may be gone (a lane that emptied): then what `opener` names now.
      (back?.isConnected ? back : opener?.current)?.focus();  // eslint-disable-line react-hooks/exhaustive-deps
    };
  }, [opener]);

  return createPortal(
    <div className={cx("fixed inset-0 z-20 flex justify-center overflow-hidden bg-scrim p-2 md:items-center md:p-6", top ? "items-start" : "items-center")}>
      <div ref={box} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}
        className={cx("flex max-h-full w-full min-w-0 flex-col rounded-l border border-line-strong bg-surface-1 shadow-window outline-none",
                      wide ? "max-w-window-wide" : "max-w-window")}>
        <header className="flex items-start justify-between gap-3 border-b border-line px-4 pt-4 pb-3">
          <div className="grid min-w-0 gap-1">
            <h2 id={titleId} className="flex min-w-0 items-center gap-2 text-lg font-semibold">{icon}<span className="truncate">{title}</span></h2>
            {note && <p className="text-sm text-ink-2">{note}</p>}
          </div>
          {tools && <div className="ml-auto flex min-w-0 flex-1 basis-col-s justify-end">{tools}</div>}
          <IconButton label="Close" onClick={onClose} className="border-transparent"><X aria-hidden className="size-icon" /></IconButton>
        </header>
        <div className={cx("min-h-0 flex-1 overflow-y-auto overscroll-contain", ground ? "bg-surface-0 p-3" : !bare && "p-4")}>{children}</div>
        {foot && <footer className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2 border-t border-line px-4 py-3">{foot}</footer>}
      </div>
    </div>,
    document.body,
  );
}
