// The Settings window (M33.11; docs/design-system/m33/settings.html, option B, the owner's pick):
// one place for every setting, laid out as the Order window was. Down the left the categories
// (Order, Nodes, Storage, GitHub CI, Agents, This browser), each with its state in words; the open
// one shows its parts under it. On the right one category's settings. One search in the head
// finds settings across every category and node, and projects, branches and workflows, and what
// it finds takes the pane's place. One foot, one Save; closing with unsaved edits asks first.
//
// Opened by the gear in the header, at the category last open, or by a shortcut on a page at its
// own place (state/settings.ts); the focus goes back to what opened it. Under 760px the list is
// the first screen, the search above it; a category opens over it with a way back. Each change
// of screen starts at its top, the focus on the entry picked, or on a phone on the way back.

import { ChevronLeft, Search, Settings } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { hasParts, placeOf, type Place } from "../../lib/settingsCats";
import { useStore } from "../../lib/store";
import { go } from "../../lib/router";
import { useMachines } from "../../state/live";
import { REMOTE_HREF } from "../header/RouteMark";
import { closeSettings, goTo, settingsStore } from "../../state/settings";
import { discardAll, forgetSave, unsavedPlaces, useUnsaved } from "../../state/settingsSave";
import { clearOnEscape } from "../../ui/clearOnEscape";
import { useMedia } from "../../ui/useMedia";
import { Window } from "../../ui/Window";
import { SettingsFoot } from "./SettingsFoot";
import { SettingsList, entryId } from "./SettingsList";
import { SettingsPane, paneTitle } from "./SettingsPane";
import { SettingsSearch } from "./SettingsSearch";
import { useSettingsData } from "./useSettingsData";

const PHONE = "(max-width: 760px)";
export const FIND_LABEL = "Find a setting, project, branch or workflow";

function Find({ value, onChange }: { value: string; onChange: (typed: string) => void }) {
  return (
    <label className="relative w-full max-w-col-l min-w-0">
      <span className="sr-only">{FIND_LABEL}</span>
      <Search aria-hidden className="pointer-events-none absolute inset-y-0 left-2 my-auto size-icon-s text-ink-2" />
      <input type="search" value={value} placeholder={FIND_LABEL} autoComplete="off" spellCheck={false}
        onChange={(event) => onChange(event.target.value)} onKeyDown={(event) => clearOnEscape(event, value, () => onChange(""))}
        className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 pr-2 pl-7 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
    </label>
  );
}

export function SettingsHost() {
  const open = useStore(settingsStore, (state) => state.at !== null);
  return open ? <SettingsWindow /> : null;
}

function SettingsWindow() {
  const base = useId();
  const { at, opener } = useStore(settingsStore);
  const machines = useMachines()?.machines ?? [];
  const names = machines.map((m) => m.name);
  const place = placeOf(at ?? { cat: "order" }, names);
  const phone = useMedia(PHONE, false);
  const [listed, setListed] = useState(true);  // a phone shows the list, not a category
  const [typed, setTyped] = useState("");
  const [asking, setAsking] = useState(false);  // closing with unsaved edits: asked first
  const [focus, setFocus] = useState<"entry" | "back" | null>(null);
  const split = useRef<HTMLDivElement>(null);
  const back = useMemo(() => ({ current: opener }), [opener]);
  const unsaved = useUnsaved();
  const searching = Boolean(typed.trim());
  useSettingsData(machines);
  // Closed, however (Escape, a link, Discard and close): with nothing unsaved every edit is
  // forgotten, those put back included, so none is kept to be sent later over another viewer's
  // change; a Save still on its way no longer writes its answer.
  useEffect(() => () => (unsavedPlaces().size ? forgetSave() : discardAll()), []);
  useEffect(() => {  // each change of screen starts at its top: the pane scrolls on its own, a phone's body with it
    split.current?.parentElement?.scrollTo?.({ top: 0 });
    split.current?.querySelector(".set-pane")?.scrollTo?.({ top: 0 });
  }, [place.cat, place.part, listed, searching]);
  useEffect(() => {
    if (!focus) return;
    const target = focus === "back" ? split.current?.querySelector<HTMLElement>("[data-back]")
      : document.getElementById(entryId(base, place.cat, hasParts(place.cat, names.length) ? place.part : undefined));
    target?.focus();
    setFocus(null);
  }, [focus, base, place.cat, place.part, names.length]);

  const pick = (next: Place) => {
    const parts = hasParts(next.cat, names.length);
    goTo(parts && phone && !next.part ? { cat: next.cat } : next);
    setTyped("");
    if (phone && parts && !next.part) return;  // the category unfolds in the list
    setListed(false);
    setFocus(phone ? "back" : "entry");
  };
  const close = () => (unsaved.size && !asking ? setAsking(true) : asking ? setAsking(false) : closeSettings());
  // Remote access is a page of its own: the window closes (asking first with unsaved edits) and the page opens.
  const leaveForRemote = () => {
    if (unsaved.size) { setAsking(true); return; }
    closeSettings();
    go(REMOTE_HREF);
  };
  const inPane = phone && !listed && !searching;
  const find = <Find value={typed} onChange={setTyped} />;
  return (
    <Window title={inPane ? paneTitle(place) : "Settings"} top icon={<Settings aria-hidden className="size-icon" />} bare wide
      opener={back} onClose={close} tools={phone ? null : find}
      foot={<SettingsFoot at={place} unsaved={unsaved} asking={asking} onKeep={() => setAsking(false)} onClose={closeSettings} />}>
      <div ref={split} className="set-split">
        {inPane ? (
          <div className="set-back">
            <button type="button" data-back className="inline-flex items-center gap-1 text-sm font-medium text-ink-1 underline"
              onClick={() => { setListed(true); setFocus("entry"); }}>
              <ChevronLeft aria-hidden className="size-icon-s" />Settings
            </button>
          </div>
        ) : phone ? <div className="set-back">{find}</div> : null}
        {(!phone || (listed && !searching)) && (
          <SettingsList base={base} open={place} current={!searching && !phone} machines={machines} unsaved={unsaved}
            phone={phone} onPick={pick} onRemote={leaveForRemote} />
        )}
        {(!phone || !listed || searching) && (searching
          ? <section aria-labelledby={`${base}-found`} className="set-pane">
              <h3 id={`${base}-found`} className="text-base font-semibold">Found for "{typed.trim()}"</h3>
              <SettingsSearch typed={typed} machines={machines} headId={`${base}-found`} onOpen={pick} />
            </section>
          : <SettingsPane base={base} at={place} machines={machines} onPick={pick} />)}
      </div>
    </Window>
  );
}
