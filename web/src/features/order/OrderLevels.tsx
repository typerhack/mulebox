// The levels, on the Order window's right side (design-system/m33/order.html, option B): one
// list of everything a level can be given to, a project, a branch name or pattern, a GitHub
// workflow and every GitHub run, with one search over all of it and what is set apart from what
// is not. "Set" lists only what has a level, as Normal is no rule; "All" lists every project
// the node has seen, those in use first. Typing finds a project by its name or by a job of it
// that waits now, and offers what was typed as a new branch pattern or workflow, which starts
// at High. A row stays the same row while its level is edited, so the focus stays on it.

import { Plus, Search } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { MAX_NAME, levelsSet, signed } from "../../lib/order";
import { SECTION_WORDS, isSet, levelEntries, restNote, shownEntries, withLevel, type LevelEntry } from "../../lib/orderFind";
import type { Rules, RulesBody } from "../../lib/types";
import { useQueue } from "../../state/live";
import { editRules } from "../../state/order";
import { Button } from "../../ui/Button";
import { Segmented } from "../../ui/Segmented";
import { LevelRow } from "./LevelRow";

// `readOnly`: this page cannot change the rules; `busy`: a save is on its way, nothing takes an edit.
interface Props { body: RulesBody; draft: Rules; readOnly: boolean; busy?: boolean }
type View = "set" | "all";

const NOTE = "text-sm text-ink-2";

// What was typed, offered as a new branch pattern or workflow when none is called exactly that.
function AddTyped({ typed, entries, found, disabled, onAdd }: { typed: string; entries: LevelEntry[]; found: LevelEntry[]; disabled: boolean; onAdd: (key: string) => void }) {
  const name = typed.trim();
  if (!name || name.length > MAX_NAME) return null;
  const taken = (kind: string) => entries.some((entry) => entry.kind === kind && entry.name === name);
  const branch = !/\s/.test(name) && !taken("branch"), workflow = !taken("workflow");
  if (!branch && !workflow) return null;
  const none = !found.some((entry) => entry.kind === "branch" || entry.kind === "workflow");
  const add = (map: "branches" | "workflows") => {
    editRules((rules) => withLevel(rules, { map, name }, 1));
    onAdd(`${map === "branches" ? "branch" : "workflow"} ${name}`);  // its row's key (lib/orderFind.ts)
  };
  return (
    <div className="flex flex-wrap items-center justify-end gap-2 text-sm text-ink-2">
      <span className="mr-auto min-w-0 flex-1 basis-col-s wrap-anywhere">{none ? "No branch or workflow is" : "Or a new one"} named "{name}".</span>
      {branch && <Button disabled={disabled} onClick={() => add("branches")}><Plus aria-hidden className="size-icon-s" />Add as a branch pattern</Button>}
      {workflow && <Button disabled={disabled} onClick={() => add("workflows")}><Plus aria-hidden className="size-icon-s" />Add as a workflow</Button>}
    </div>
  );
}

export function OrderLevels({ body, draft, readOnly, busy = false }: Props) {
  const id = useId();
  const queued = useQueue()?.queued ?? [];
  const [view, setView] = useState<View>(() => (levelsSet(body.rules) ? "set" : "all"));
  const [typed, setTyped] = useState("");
  const locked = readOnly || busy;
  const entries = levelEntries(body, draft, queued, body.now ?? Date.now() / 1000);
  // Rows edited under "Set" stay listed there until the view is picked again.
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());
  const rows = shownEntries(entries, view, typed, kept);
  const pick = (next: View) => { setKept(new Set()); setView(next); };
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
  const sections = view === "all" && !searching && Boolean(body.project_activity);
  const set = entries.filter(isSet).length;
  const change = (entry: LevelEntry, level: number) => {
    if (view === "set") setKept((keys) => new Set([...keys, entry.key]));
    editRules((rules) => withLevel(rules, entry, level));
  };
  const list: ReactNode[] = [];
  rows.forEach((entry, index) => {
    if (sections && entry.section !== rows[index - 1]?.section) {
      list.push(<li key={`h ${entry.section}`}><h5 className="pt-3 text-sm text-ink-2">{SECTION_WORDS[entry.section]}</h5></li>);
    }
    list.push(<LevelRow key={entry.key} entry={entry} typed={typed} words={body.levels.words} disabled={locked}
      onChange={(level) => change(entry, level)} />);
  });
  return (
    <section aria-labelledby={`${id}-h`}>
      <div className="grid gap-1">
        <h4 id={`${id}-h`} className="text-sm font-semibold text-ink-2">Levels, in every choice</h4>
        <p className={NOTE}>They say whose work matters; the choice only orders equals.</p>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <label className="relative min-w-0 flex-1 basis-col-s">
          <span className="sr-only">Find a project, branch, workflow or waiting job</span>
          <Search aria-hidden className="pointer-events-none absolute inset-y-0 left-2 my-auto size-icon-s text-ink-2" />
          <input type="search" value={typed} placeholder="Find a project, branch, workflow or waiting job" autoComplete="off" spellCheck={false}
            onChange={(event) => { setTyped(event.target.value); if (event.target.value.trim()) pick("all"); }}
            className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 pr-2 pl-7 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
        </label>
        <Segmented small label="Which levels to list" value={view} onChange={pick}
          choices={[{ value: "set", label: `Set ${set}` }, { value: "all", label: "All" }]} />
      </div>
      <div className="grid gap-2">
        {list.length > 0 && <ul ref={listRef} aria-labelledby={`${id}-h`} className="border-t border-line">{list}</ul>}
        {searching && !rows.length && (
          <p className={`${NOTE} min-w-0 wrap-anywhere`}>
            {view === "set" ? "Nothing with a level has" : "No project or waiting job has"} "{typed.trim()}" in its name.
          </p>
        )}
        {searching && !readOnly && <AddTyped typed={typed} entries={entries} found={rows} disabled={busy} onAdd={setAdded} />}
        {!searching && view === "set" && (
          <p className={NOTE}>
            {!rows.length && "No level is set. "}{restNote(entries)} Find one above, or see{" "}
            <button type="button" className="font-medium text-ink-1 underline" onClick={() => pick("all")}>All</button>.
          </p>
        )}
        {(body.levels.min < -1 || body.levels.max > 1) && (
          <p className={NOTE}>
            Levels from {signed(body.levels.min)} to {signed(body.levels.max)} can be set with <code>mulebox queue rules</code>; one set there shows here as its number.
          </p>
        )}
      </div>
    </section>
  );
}
