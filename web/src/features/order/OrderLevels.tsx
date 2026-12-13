// The levels of one category of the Order window (design-system/m33/order-2.html, option D):
// Projects, Branches or GitHub runs (every GitHub run, always in sight on top, then workflows),
// each with its own find and "Set" or "All": "Set" lists only what has a level, as Normal is no rule; "All" lists
// every project the node has seen, those in use first. With `query` (the search in the
// window's head) it lists what that finds across all three, grouped by kind and counted aloud,
// with no find of its own. Typing offers what was typed as a new branch pattern or workflow where the pane
// holds that kind; it starts at High. A row stays the same row while its level is edited, so
// the focus stays on it.

import { Plus, Search } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { MAX_NAME, signed } from "../../lib/order";
import { SECTION_WORDS, isSet, levelEntries, restNote, shownEntries, withLevel, type LevelEntry, type LevelKind, type Section } from "../../lib/orderFind";
import type { Rules, RulesBody } from "../../lib/types";
import { useQueue } from "../../state/live";
import { editRules } from "../../state/order";
import { Button } from "../../ui/Button";
import { clearOnEscape } from "../../ui/clearOnEscape";
import { Segmented } from "../../ui/Segmented";
import { LevelRow } from "./LevelRow";

// `readOnly`: this page cannot change the rules; `busy`: a save is on its way, nothing takes an edit.
interface Props { body: RulesBody; draft: Rules; readOnly: boolean; busy?: boolean; kinds: LevelKind[]; query?: string; labelledBy: string }
type View = "set" | "all";
type Map = "branches" | "workflows";

const NOTE = "text-sm text-ink-2";
const FIND: Record<string, string> = {
  project: "Find a project or job", branch: "Find or add a branch, such as release/*", workflow: "Find or add a workflow by name",
};
// Found across every kind: grouped by kind, a project's two groups as one.
const KIND_WORDS: Record<Section, string> = { active: "Projects", other: "Projects", branches: "Branches", workflows: "GitHub workflows", github: "GitHub" };

// What was typed, offered as a new branch pattern or workflow when none is called exactly that:
// one line, naming only the kinds offered (a name with a space is never a branch).
function addable(typed: string, entries: LevelEntry[], maps: Map[]): Map[] {
  const name = typed.trim();
  if (!name || name.length > MAX_NAME) return [];
  const taken = (kind: string) => entries.some((entry) => entry.kind === kind && entry.name === name);
  return maps.filter((map) => (map === "branches" ? !/\s/.test(name) && !taken("branch") : !taken("workflow")));
}

function AddTyped({ typed, offered, found, disabled, onAdd }: { typed: string; offered: Map[]; found: boolean; disabled: boolean; onAdd: (key: string) => void }) {
  const name = typed.trim();
  if (!offered.length) return null;
  const add = (map: Map) => {
    editRules((rules) => withLevel(rules, { map, name }, 1));
    onAdd(`${map === "branches" ? "branch" : "workflow"} ${name}`);  // its row's key (lib/orderFind.ts)
  };
  const what = offered.length > 1 ? "branch or workflow" : offered[0] === "branches" ? "branch" : "workflow";
  return (
    <div className="flex flex-wrap items-center justify-end gap-2 text-sm text-ink-2">
      <span className="mr-auto min-w-0 flex-1 basis-col-s wrap-anywhere">{found ? `Or add "${name}" as a new ${what}.` : `No ${what} is named "${name}".`}</span>
      {offered.includes("branches") && <Button disabled={disabled} onClick={() => add("branches")}><Plus aria-hidden className="size-icon-s" />Add as a branch pattern</Button>}
      {offered.includes("workflows") && <Button disabled={disabled} onClick={() => add("workflows")}><Plus aria-hidden className="size-icon-s" />Add as a workflow</Button>}
    </div>
  );
}

export function OrderLevels({ body, draft, readOnly, busy = false, kinds, query, labelledBy }: Props) {
  const id = useId();
  const queued = useQueue()?.queued ?? [];
  const across = query !== undefined;
  const all = levelEntries(body, draft, queued, body.now ?? Date.now() / 1000);
  // In its own category, every GitHub run comes before the workflows, as it weighs runs against jobs.
  // In its own category every GitHub run is one fixed row, always in sight above the workflows.
  const pinned = across ? undefined : all.find((entry) => entry.kind === "github" && kinds.includes("github"));
  const entries = across ? all : all.filter((entry) => kinds.includes(entry.kind) && entry.kind !== "github");
  const [view, setView] = useState<View>(() => (entries.some((entry) => entry.saved !== 0) ? "set" : "all"));
  const [own, setOwn] = useState("");
  const typed = across ? query : own;
  const locked = readOnly || busy;
  // Rows edited under "Set" stay listed there until the view is picked again.
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());
  const rows = shownEntries(entries, across ? "all" : view, typed, kept);
  const pick = (next: View) => { setKept(new Set()); setView(next); };
  const maps: Map[] = across ? ["branches", "workflows"]
    : [...(kinds.includes("branch") ? ["branches" as const] : []), ...(kinds.includes("workflow") ? ["workflows" as const] : [])];
  // A level just added: the button that added it is gone with the offer, so the focus goes to
  // the new row's chosen level, the next thing to set.
  const listRef = useRef<HTMLUListElement>(null);
  const [added, setAdded] = useState<string | null>(null);
  useEffect(() => {
    if (!added) return;
    const row = [...(listRef.current?.querySelectorAll<HTMLElement>("[data-level]") ?? [])].find((one) => one.dataset.level === added);
    row?.querySelector<HTMLElement>("[role=radio][aria-checked=true]")?.focus();
    setAdded(null);
  }, [added]);
  const searching = Boolean(typed.trim());
  const words = across ? KIND_WORDS : SECTION_WORDS;
  // Projects are headed by use whenever the node says how they were used; elsewhere a heading
  // only parts two kinds.
  const grouped = !across && kinds.includes("project") ? view === "all" && !searching && Boolean(body.project_activity)
    : new Set(rows.map((entry) => words[entry.section])).size > 1;
  const set = entries.filter(isSet).length;
  const change = (entry: LevelEntry, level: number) => {
    if (!across && view === "set") setKept((keys) => new Set([...keys, entry.key]));
    editRules((rules) => withLevel(rules, entry, level));
  };
  const list: ReactNode[] = [];
  rows.forEach((entry, index) => {
    const heading = words[entry.section];
    if (grouped && heading !== (index ? words[rows[index - 1].section] : null)) {
      list.push(<li key={`h ${heading}`}><h5 className="pt-3 text-sm text-ink-2">{heading}</h5></li>);
    }
    list.push(<LevelRow key={entry.key} entry={entry} typed={typed} words={body.levels.words} disabled={locked}
      onChange={(level) => change(entry, level)} />);
  });
  const offered = searching && !readOnly ? addable(typed, entries, maps) : [];
  const more = entries.length > rows.length;  // "All" would list more than "Set" does
  // The note on levels the CLI can set, only where one such is stored.
  const wide = (across ? all : [...entries, ...(pinned ? [pinned] : [])]).some((entry) => entry.saved < -1 || entry.saved > 1);
  const finds = FIND[kinds.includes("project") ? "project" : kinds.includes("branch") ? "branch" : "workflow"];
  return (
    <div className="grid gap-3">
      {pinned && (
        <ul aria-label="Every GitHub run" className="border-t border-line">
          <LevelRow entry={pinned} typed="" words={body.levels.words} disabled={locked} onChange={(level) => change(pinned, level)} />
        </ul>
      )}
      {pinned && <h4 className="text-sm font-semibold text-ink-2">Workflows</h4>}
      {across && (
        <p role="status" className="text-sm text-ink-2">
          {rows.length ? `${rows.length} found across projects, branches and workflows.` : "Nothing found across projects, branches and workflows."}
        </p>
      )}
      {!across && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <label className="relative min-w-0 flex-1 basis-col-s">
            <span className="sr-only">{finds}</span>
            <Search aria-hidden className="pointer-events-none absolute inset-y-0 left-2 my-auto size-icon-s text-ink-2" />
            <input id={`${id}-find`} type="search" value={own} placeholder={finds} autoComplete="off" spellCheck={false}
              onChange={(event) => { setOwn(event.target.value); if (event.target.value.trim()) pick("all"); }}
              onKeyDown={(event) => clearOnEscape(event, own, () => setOwn(""))}
              className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 pr-2 pl-7 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
          </label>
          <Segmented small label="Which levels to list" value={view} onChange={pick}
            choices={[{ value: "set", label: `Set ${set}` }, { value: "all", label: "All" }]} />
        </div>
      )}
      {list.length > 0 && <ul ref={listRef} aria-labelledby={labelledBy} className="border-t border-line">{list}</ul>}
      {searching && !rows.length && !offered.length && (
        <p className={`${NOTE} min-w-0 wrap-anywhere`}>
          {!across && view === "set" ? "Nothing with a level has" : "Nothing here has"} "{typed.trim()}" in its name.
        </p>
      )}
      <AddTyped typed={typed} offered={offered} found={rows.length > 0} disabled={busy} onAdd={setAdded} />
      {!searching && !across && view === "set" && (
        <p className={NOTE}>
          {!rows.length && "No level is set here. "}{restNote(entries)}
          {more && <> Find one above, or see{" "}
            <button type="button" className="font-medium text-ink-1 underline" onClick={() => pick("all")}>All</button>.</>}
        </p>
      )}
      {wide && (body.levels.min < -1 || body.levels.max > 1) && (
        <p className={NOTE}>
          Levels from {signed(body.levels.min)} to {signed(body.levels.max)} can be set with <code>mulebox queue rules</code>; one set there shows here as its number.
        </p>
      )}
    </div>
  );
}
