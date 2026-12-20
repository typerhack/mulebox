// Whether the nodes reach the internet, in the header (M33.16; docs/design-system/m33/internet.html,
// option A, the owner's pick): a mark of its own between the route mark and the notices mark.
// Connected, one quiet outline cloud with no box and no word. No internet, a red box with
// "No internet" ("No internet since 10:42" from 1361 px); partly, an amber box ("Partly", or the
// node's name when one of several); not known, a dashed circle, never the cloud. Beside a route
// mark it is one step shorter, so the bar stays one line; on a phone the icon alone. Pressing it
// opens the panel with what was checked (InternetPanel.tsx).

import { useEffect, useRef } from "react";

import { summarize } from "../../lib/internet";
import { useStore } from "../../lib/store";
import { useMachines } from "../../state/live";
import { netMarkRef, netOpenStore, noteInternet } from "../../state/internet";
import { cx } from "../../ui/cx";
import { Tip } from "../../ui/Tip";
import { InternetPanel, NET_ICON, NET_TONE } from "./InternetPanel";

const BOX = {
  connected: "border-transparent text-ink-2",
  unknown: "border-transparent text-ink-2",
  out: "border-danger bg-failed-soft text-ink-1",
  partly: "border-warning bg-warning-soft text-ink-1",
};

export function InternetMark({ phone, beside }: { phone?: boolean; beside?: boolean }) {
  const machines = useMachines()?.machines;
  const open = useStore(netOpenStore);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (machines) noteInternet(machines); }, [machines]);
  useEffect(() => {
    netMarkRef.current = button.current;
    return () => { netMarkRef.current = null; netOpenStore.set(false); };
  }, []);
  if (!machines?.length) return null;   // before the first panel, or no node yet: nothing to say
  const summary = summarize(machines), Icon = NET_ICON[summary.state];
  const wrong = summary.state === "out" || summary.state === "partly";
  // Words only when something is wrong, never on a phone. Beside a route mark one step shorter:
  // the short words from 1361 px, the icon alone under it; else the short words under 1361 px
  // and the sentence from there.
  const words = wrong && !phone && (beside
    ? <span className="num max-xl:hidden">{summary.short}</span>
    : <><span className="num xl:hidden">{summary.short}</span><span className="num max-xl:hidden">{summary.long}</span></>);
  const shape = !words ? "w-ctl-icon touch:w-ctl-touch" : beside ? "max-xl:w-ctl-icon xl:px-2" : "px-2";
  return (
    <>
      <Tip text={summary.tip}>
        <button ref={button} type="button" aria-haspopup="dialog" aria-expanded={open} aria-label={`Internet: ${summary.tip}`}
          onClick={() => netOpenStore.set(!open)}
          className={cx("internet-mark inline-flex h-ctl-icon flex-none items-center justify-center gap-1 rounded-m border text-sm font-medium whitespace-nowrap transition-colors",
                        "hover:border-ink-1 hover:bg-surface-3 open:border-ink-1 open:bg-surface-3 touch:h-ctl-touch",
                        BOX[summary.state], shape)}>
          <Icon aria-hidden className={cx("status-icon size-icon flex-none", NET_TONE[summary.state])} />
          {words}
        </button>
      </Tip>
      {open && <InternetPanel summary={summary} machines={machines} opener={button} onClose={() => netOpenStore.set(false)} />}
    </>
  );
}
