// The remote-access route mark (M27.10, mark 1, the user's pick; drawn beside the notices mark
// in docs/design-system/m33/notices.html, part 2): how the node is reached from away, in words
// in the bar. "Away until 21:30" in ink while away mode is on and the relay connected, "Relay unreachable" in an amber
// box, the fix being a notice. From 1361px the whole sentence, under it the icon and one word,
// on a phone the icon alone; the sentence is always its tooltip and name. It leads to the Remote
// access page. With away mode off it stays as its icon alone, quiet, so the page's settings, audit
// log and settings history are one click away (the owner, 2026-12-21). With no route (no gateway
// on the node, or a node that reports none) it is absent.

import { CircleDashed, Route, RouteOff, Unplug, type LucideIcon } from "lucide-react";

import { routeWords, type RemoteRoute, type RouteLook, type RouteState } from "../../lib/route";
import { cx } from "../../ui/cx";
import { Tip } from "../../ui/Tip";

export const REMOTE_HREF = "#/remote";
// The relay's own icon, as on a job card sent through it ("via relay"): crossed out while away
// mode is off, grey while it connects, in ink once connected (the owner's pick, 2026-12-21).
const ICON: Record<RouteState, LucideIcon> = { off: RouteOff, away: Route, nodes: Route, connecting: Route, unreachable: Unplug, unknown: CircleDashed };
const BOX: Record<RouteLook, string> = {
  calm: "border-line-strong bg-surface-1 text-ink-1", quiet: "border-transparent text-ink-2",
  warning: "border-warning bg-warning-soft text-ink-1",
};

export function RouteMark({ route, phone }: { route: RemoteRoute | null; phone?: boolean }) {
  if (!route) return null;
  const words = routeWords(route), Icon = ICON[route.state] ?? CircleDashed;
  const iconOnly = phone || !words.short;
  return (
    <Tip text={`${words.long}. Open Remote access`}>
      <a href={REMOTE_HREF} aria-label={`${words.long}. Open Remote access`}
        className={cx("inline-flex h-ctl-icon flex-none items-center justify-center gap-1 rounded-m border text-sm font-medium whitespace-nowrap no-underline transition-colors",
                      "hover:border-ink-1 hover:bg-surface-3", iconOnly ? "w-ctl-s h-ctl-s" : "px-2", BOX[words.look])}>
        <Icon aria-hidden className={cx("status-icon size-icon", words.look === "warning" && "text-warning")} />
        {!iconOnly && <><span className="num xl:hidden">{words.short}</span><span className="num max-xl:hidden">{words.long}</span></>}
      </a>
    </Tip>
  );
}
