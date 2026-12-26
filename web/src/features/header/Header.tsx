// The header: the name and version, the views (Storage with the count of what waits there), the three marks (how the node is
// reached from away, whether it reaches the internet, M33.16, then the notices: docs/design-system/m33/notices.html,
// part 2), Queue actions, whether
// the page is live, the meters and theme switches, and the gear that opens the Settings window
// (M33.11, header 1 of docs/design-system/m33/settings.html).
//
// Under 760px it is two lines (docs/design-system/phone-header-mockup.html, option A): the name
// with what is read and acted on (live, the three marks, Queue actions, three dots), then
// the views, spread edge to edge. Settings, the meters and the theme are in the three dots (More.tsx).

import { ChartColumn, Cpu, HardDrive, History, List, LogOut, Radio, Server, type LucideIcon } from "lucide-react";

import { away, AWAY_VIEWS } from "../../lib/away";
import type { Route } from "../../lib/router";
import { useStore } from "../../lib/store";
import { suggestionCount } from "../../lib/storage";
import { DECIDE_ID } from "../storage/Overview";
import { connStore, healthStore, signOut } from "../../state/live";
import { useStorage } from "../../state/storage";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { Tip } from "../../ui/Tip";
import { useMedia } from "../../ui/useMedia";
import { QueueActions } from "../jobs/QueueActions";
import { Logo } from "../../ui/Logo";
import { More } from "./More";
import { MeterSwitch, ThemeSwitch } from "./Switches";
import { SettingsButton } from "../settings/SettingsButton";
import { NoticesMark } from "../notices/NoticesMark";
import { routeStore } from "../../state/route";
import { AwayMark } from "../away/AwayMark";
import { RouteMark } from "./RouteMark";
import { InternetMark } from "../internet/InternetMark";

const VIEWS: [Route["page"], string, string, LucideIcon][] = [
  ["queue", "#/", "Queue", List], ["machines", "#/machines", "Machines", Server],
  ["storage", "#/storage", "Storage", HardDrive],
  ["history", "#/history", "History", History], ["stats", "#/stats", "Statistics", ChartColumn],
  ["usage", "#/usage", "Usage", Cpu],
];
const PHONE = "(max-width: 760px)";  // theme.css, --breakpoint-md: where the views leave the name's line

// `mark` is the phone's: the icon alone, in an amber box while not connected, so the change is a
// shape as well as a colour.
function Live({ mark }: { mark?: boolean }) {
  const conn = useStore(connStore);
  const live = conn.state === "live";
  return (
    <Tip text={live ? "Connected, updating live" : "Not connected; the page shows what it last heard"}>
      {mark ? (
        <span role="status" className={cx("inline-grid size-ctl-s flex-none place-items-center rounded-m border",
          live ? "border-transparent text-passed" : "border-warning bg-warning-soft text-warning")}>
          <Radio aria-hidden className="status-icon size-icon" /><span className="sr-only">{conn.text}</span>
        </span>
      ) : (
        <span role="status" className="inline-flex items-center gap-2 px-1 text-sm font-medium whitespace-nowrap text-ink-2">
          <Radio aria-hidden className={cx("status-icon size-icon", live ? "text-passed" : "text-warning")} />
          <span className="max-touch:sr-only">{conn.text}</span>
        </span>
      )}
    </Tip>
  );
}

const Brand = () => (
  <a href="#/" className="brand inline-flex items-center gap-2 text-lg font-semibold tracking-tight no-underline">
    <Logo />mulebox
  </a>
);

// The Storage count leads to what it counts: once the Overview is drawn, its "To decide" heading
// is scrolled into view and focused (the owner, 2026-12-13: the number led to a page whose
// question sat below the fold). Tried on each frame for about a second, as the page draws.
function goToQuestions() {
  let tries = 60;
  const look = () => {
    const heading = document.getElementById(DECIDE_ID);
    if (heading) {
      heading.scrollIntoView({ block: "start", behavior: "smooth" });
      heading.focus({ preventScroll: true });
    } else if (--tries > 0) requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
}

function Views({ current, className }: { current: Route["page"]; className: string }) {
  const asks = suggestionCount(useStorage().body);  // idle projects that wait for a word, on Storage
  return (
    <nav aria-label="Views" className={className}>
      {VIEWS.filter(([id]) => !away() || AWAY_VIEWS.has(id)).map(([id, href, name, Icon]) => (
        <a key={id} href={href} aria-current={id === current ? "page" : undefined}
          onClick={id === "storage" && asks > 0 ? goToQuestions : undefined}
          className="inline-flex min-h-head items-center gap-2 border-y-2 border-transparent font-medium whitespace-nowrap text-ink-2 no-underline hover:text-ink-1 on:border-b-accent on:font-semibold on:text-ink-1 max-md:min-h-ctl-touch">
          <Icon aria-hidden className="size-icon max-touch:hidden" /><span>{name}</span>
          {id === "storage" && asks > 0 && (
            <span role="img" aria-label={`${asks} to decide`} title={`${asks} idle ${asks === 1 ? "project" : "projects"} to decide on`}
              className="num rounded-full bg-ink-1 px-1 text-xs leading-normal font-semibold text-surface-1 touch:size-2 touch:px-0">
              <span className="touch:hidden">{asks}</span>{/* a dot on a phone, so the views stay on one line */}
            </span>
          )}
        </a>
      ))}
    </nav>
  );
}

export function Header({ page }: { page: Route["page"] }) {
  const health = useStore(healthStore), route = useStore(routeStore);
  const phone = useMedia(PHONE, false), at = away();
  const current = page === "job" ? "queue" : page === "retired" ? "storage" : page;
  if (phone) {
    return (
      <header className="sticky top-0 z-10 border-b border-line bg-surface-0">
        <div className="flex min-h-head items-center gap-2 px-gutter">
          <Brand />
          <div className="ml-auto flex items-center gap-2">
            <Live mark />
            {at ? <AwayMark at={at} phone /> : <RouteMark route={route} phone />}
            <InternetMark phone />
            <NoticesMark />
            <div className="-mr-3 flex">{/* the last icon ends on the gutter */}
              <QueueActions bare />
              <More />
            </div>
          </div>
        </div>
        <Views current={current} className="flex flex-wrap justify-between gap-x-2 border-t border-line px-gutter" />
      </header>
    );
  }
  return (
    <header className="sticky top-0 z-10 border-b border-line bg-surface-0">
      <div className="flex min-h-head flex-wrap items-center gap-x-3 px-gutter max-md:gap-x-2">
        <Brand />
        <span className="font-mono text-xs text-ink-3">{health.version ?? ""}</span>
        <Views current={current}
          className="ml-4 flex gap-x-5 self-stretch touch:gap-x-2 max-md:order-3 max-md:ml-0 max-md:basis-full max-md:flex-wrap max-md:border-t max-md:border-line" />
        <div className="ml-auto flex items-center gap-2">
          {at ? <AwayMark at={at} /> : <RouteMark route={route} />}
          <InternetMark beside={route !== null || at !== null} />
          <NoticesMark />
          <QueueActions />
          <Live />
          <MeterSwitch />
          <ThemeSwitch />
          {!at && <SettingsButton />}
          {health.sign_in && (
            <Button tone="ghost" onClick={() => void signOut()}>
              <LogOut aria-hidden className="size-icon-s" /><span className="max-md:sr-only">Sign out</span>
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
