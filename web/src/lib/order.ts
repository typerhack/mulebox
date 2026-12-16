// The order rules of the line, without React: what a level is called and what changed between
// the stored rules and the ones being edited (docs/design.md, Order of the line;
// coordinator/line_rules.py). The mode and its switches: orderMode.ts; the line a waiting row
// shows for its place: orderPlace.ts; the levels as the Order window lists them: orderFind.ts.

import type { Choice } from "../ui/Segmented";
import { ago, day } from "./format";
import type { Rules, RulesBody } from "./types";

export type LevelMap = "projects" | "branches" | "workflows";
export const LEVEL_MAPS: LevelMap[] = ["projects", "branches", "workflows"];
export const WORDS: Record<string, number> = { low: -1, normal: 0, high: 1 };
export const MAX_AGING_MIN = 24 * 60;
export const MAX_NAME = 100;
// What is not a map of levels: sent whole when it differs. The mode and the quick lane's fields
// are absent from a coordinator before M16.11, on both sides, so they never differ there.
const PLAIN = ["github", "aging_min", "shortest_first", "fair_turns", "mode", "quick_lane", "quick_limit_s", "quick_place"] as const;

// A level by its name, 0 when the name has none. Never the plain `map[name]`: a project may be
// called "constructor" or "toString", and an object answers those with a function of its own.
export const levelOf = (map: Record<string, number>, name: string): number => (Object.hasOwn(map, name) ? map[name] : 0);

export const signed = (level: number) => (level > 0 ? `+${level}` : String(level));

// low, normal or high; any other stored level as its number.
export function levelName(level: number, words: Record<string, number> = WORDS): string {
  return Object.keys(words).find((word) => words[word] === level) ?? signed(level);
}

// The choices a level offers: High, Normal, Low, and the stored number when it is none of them.
export function levelChoices(saved: number, words: Record<string, number> = WORDS): Choice<number>[] {
  const named = [["high", "High"], ["normal", "Normal"], ["low", "Low"]]
    .filter(([word]) => Object.hasOwn(words, word)).map(([word, label]) => ({ value: words[word], label }));
  return named.some(({ value }) => value === saved) ? named : [...named, { value: saved, label: signed(saved) }];
}

// What to send so the stored rules become the edited ones: only what differs. Maps merge entry
// by entry on the server, and a level of 0 removes one.
export function changeOf(saved: Rules, draft: Rules): Partial<Rules> {
  const change: Partial<Rules> = {};
  for (const map of LEVEL_MAPS) {
    const entries = new Map<string, number>();
    for (const name of new Set([...Object.keys(saved[map]), ...Object.keys(draft[map])])) {
      const was = levelOf(saved[map], name), now = levelOf(draft[map], name);
      if (was !== now) entries.set(name, now);
    }
    if (entries.size) change[map] = Object.fromEntries(entries);
  }
  for (const name of PLAIN) if (saved[name] !== draft[name]) Object.assign(change, { [name]: draft[name] });
  return change;
}

// The rules with `change` (changeOf's shape) laid over them: maps entry by entry, a level of 0
// kept as an entry so its row stays in the list while it is being edited.
export function applyChange(rules: Rules, change: Partial<Rules>): Rules {
  const out: Rules = { ...rules, ...change };
  for (const map of LEVEL_MAPS) out[map] = { ...rules[map], ...change[map] };
  return out;
}

export const isDirty = (saved: Rules, draft: Rules) => Object.keys(changeOf(saved, draft)).length > 0;
export const isDefault = (body: RulesBody) => !isDirty(body.defaults, body.rules);

// The projects to set a level for: every one the node has seen, every one with a level and
// every one with a job waiting now (`waiting`, from the live queue, so a project new since the
// rules were read has its row at once). In two groups: those with a job or a GitHub run in the
// last seven days (or one waiting now), by name, then the rest, the latest run first and one
// that never ran last. `flat` when the answer does not say how the projects were used: then
// there is one group, as before. Names are looked up in Maps, so any name is only a name. A
// retired project (`body.retired`, M33.4) is not listed: its level is kept, hidden, and saved as
// it was, and shows again once the project is back.
export interface ProjectRow { name: string; last_run: number | null; runs_7d: number; waiting: number }

export function projectGroups(body: RulesBody, draft: Rules, waiting: ReadonlyMap<string, number> = new Map()) {
  const used = new Map((body.project_activity ?? []).map((entry) => [entry.name, entry]));
  const gone = new Set(body.retired ?? []);
  const names = [...new Set([...body.projects, ...used.keys(), ...Object.keys(body.rules.projects), ...Object.keys(draft.projects), ...waiting.keys()])]
    .filter((name) => !gone.has(name));
  const rows: ProjectRow[] = names.map((name) =>
    ({ name, last_run: used.get(name)?.last_run ?? null, runs_7d: used.get(name)?.runs_7d ?? 0, waiting: waiting.get(name) ?? 0 }));
  if (!body.project_activity) return { flat: true, active: rows, other: [] };
  const isActive = (row: ProjectRow) => row.runs_7d > 0 || row.waiting > 0;
  const byName = (a: ProjectRow, b: ProjectRow) => a.name.localeCompare(b.name);
  return { flat: false, active: rows.filter(isActive).sort(byName),
           other: rows.filter((row) => !isActive(row)).sort((a, b) => (b.last_run ?? 0) - (a.last_run ?? 0) || byName(a, b)) };
}

// The one fact beside a project's name: what waits now, else how much it ran this week and when
// last; for a project not used this week, the day of its last run.
export function projectNote(row: ProjectRow, now: number, flat = false): string | undefined {
  const waits = row.waiting ? `${row.waiting} waiting` : undefined;
  if (flat) return waits;
  const runs = `${row.runs_7d} ${row.runs_7d === 1 ? "run" : "runs"}`;
  if (waits) return row.runs_7d ? `${waits}, ${runs}` : waits;
  if (row.runs_7d) return `${runs}, last ${ago(row.last_run, now).replace(/^now$/, "just now")}`;
  return row.last_run ? `last run ${day(row.last_run, now)}` : "no run yet";
}

// How many levels are set: the entries that are not normal, and GitHub runs when not normal.
export function levelsSet(rules: Rules): number {
  return LEVEL_MAPS.reduce((sum, map) => sum + Object.values(rules[map]).filter(Boolean).length, 0)
    + (rules.github ? 1 : 0);
}

// A new branch pattern or workflow name, or why it cannot be added.
export function nameProblem(name: string, taken: Record<string, number>): string | null {
  if (!name) return "Type a name first.";
  if (name.length > MAX_NAME) return `At most ${MAX_NAME} characters.`;
  if (Object.hasOwn(taken, name)) return "It is already in the list.";
  return null;
}
