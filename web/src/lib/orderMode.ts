// The order choice (docs/design.md, Order modes and the quick lane): Arrival, Quick jobs first
// or Custom, presets over the same rules. A mode says which switches are in force; the stored
// switches are kept whatever the mode, so going back to Custom finds them as they were. A
// coordinator before M16.11 sends no mode: its switches are simply what is stored.

import type { Mode, QuickFacts, Rules } from "./types";

export const MODES: { id: Mode; name: string; says: string }[] = [
  { id: "arrival", name: "Arrival", says: "First come, first served, as on a new install." },
  { id: "quick", name: "Quick jobs first",
    says: "A job that always ends fast passes a long one once, and one at a time runs beside full slots." },
  { id: "custom", name: "Custom", says: "Your own mix of the switches, set under Rules." },
];
export const modeName = (mode: Mode | undefined) => MODES.find(({ id }) => id === mode)?.name ?? null;

export type SwitchName = "quick_lane" | "fair_turns" | "shortest_first";
export const SWITCH_WORDS: Record<SwitchName, string> =
  { quick_lane: "Quick lane", fair_turns: "Fair turns", shortest_first: "Shortest first" };
const SWITCHES = Object.keys(SWITCH_WORDS) as SwitchName[];
export const DEFAULT_LIMIT_S = 60;

// The rules as their mode applies them (line_rules.py, Rules.effective): Arrival turns every
// switch off, Quick jobs first has the lane alone on, Custom keeps them as set.
export function inForce(rules: Rules): Rules {
  if (!rules.mode || rules.mode === "custom") return rules;
  return { ...rules, shortest_first: false, fair_turns: false, quick_lane: rules.mode === "quick" };
}

export const limitOf = (rules: Rules) => rules.quick_limit_s ?? DEFAULT_LIMIT_S;

type Switches = Pick<Rules, SwitchName>;
const switchesOf = (rules: Rules): Record<SwitchName, boolean> =>
  ({ quick_lane: Boolean(rules.quick_lane), fair_turns: Boolean(rules.fair_turns), shortest_first: Boolean(rules.shortest_first) });

// A switch that moved the choice to Custom: which one and to what, the switches as that left
// them (`after`), and the choice and stored switches from before (`back`).
export interface Moved { from: Mode; name: SwitchName; on: boolean; after: Record<SwitchName, boolean>; back: Switches & { mode: Mode } }

// A switch moved. `touched` names the switches whose value is now the owner's own: under
// Custom, or on an older coordinator, that switch alone. Under another choice the owner asked
// for that switch to work: the choice goes to Custom with the switches as they were in force
// and this one changed, all three then the owner's (the line they saw is the line they save,
// whatever another viewer stores meanwhile), and `moved` says how to undo it.
export function flip(rules: Rules, name: SwitchName, on: boolean): { rules: Rules; moved: Moved | null; touched: SwitchName[] } {
  if (!rules.mode || rules.mode === "custom") return { rules: { ...rules, [name]: on }, moved: null, touched: [name] };
  const next: Rules = { ...rules, mode: "custom", ...switchesOf(inForce(rules)), [name]: on };
  const back = { mode: rules.mode, quick_lane: rules.quick_lane, fair_turns: rules.fair_turns, shortest_first: rules.shortest_first };
  return { rules: next, moved: { from: rules.mode, name, on, after: switchesOf(next), back }, touched: SWITCHES };
}

// What Undo takes back: the whole move while no other switch was changed since ("all": the
// choice and the switches as before), else that one switch alone ("one": the later edits stay,
// under Custom).
export function undoKind(draft: Rules, moved: Moved): "all" | "one" {
  const now = switchesOf(draft);
  return draft.mode === "custom" && SWITCHES.every((each) => each === moved.name || now[each] === moved.after[each]) ? "all" : "one";
}
export const undone = (draft: Rules, moved: Moved): Rules =>
  (undoKind(draft, moved) === "all" ? { ...draft, ...moved.back } : { ...draft, [moved.name]: !moved.on });

// How many of the jobs waiting now the lane would call quick under `limit` (quick_lane.py,
// Lane.quick): enough past runs, the longest of them under the limit.
export function quickCount(now: { min_runs: number; waiting: QuickFacts[] } | undefined, limit: number) {
  if (!now) return null;
  const quick = now.waiting.filter((job) => job.can && job.runs >= now.min_runs && job.longest_s !== null && job.longest_s < limit);
  return { quick: quick.length, of: now.waiting.length };
}
