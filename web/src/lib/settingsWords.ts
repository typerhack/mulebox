// The state of each line of the Settings window's list, in words (option B of
// docs/design-system/m33/settings.html): what a category or node holds now, as edited, so the
// list is read before anything is opened.

import { ago, plural } from "./format";
import { MODE_WORD, type GateBody } from "./gate";
import { isDefault, levelsSet } from "./order";
import { stateOf } from "./orderCategories";
import { modeName } from "./orderMode";
import { OFF, priorityLabel, rowOf, type Draft, type NodeSettings } from "./nodeSettings";
import { sizeLabel } from "./storage";
import type { Machine, Rules, RulesBody } from "./types";

export function orderWords(body: RulesBody | null, draft: Rules | null): string {
  if (!body || !draft) return "Reading";
  const set = levelsSet(draft);
  return `${stateOf("order", draft, body)}${set ? `, ${plural(set, "level")} set` : ""}`;
}

// The line as it is ordered now, by what is stored: never by an edit not yet saved.
export function orderNote(body: RulesBody): string {
  if (isDefault(body)) return "Defaults: first come, first served, moved by hand with the arrows.";
  const name = modeName(body.rules.mode);
  if (!name) return "Rules are on. Each waiting row says why it stands where it does.";
  return body.rules.mode === "arrival" && !levelsSet(body.rules) ? `${name}: first come, first served, moved by hand with the arrows.`
    : `${name}. Each waiting row says why it stands where it does.`;
}

export interface NodeRead { view: NodeSettings | null; draft: Draft }

const offline = (machine: Machine) =>
  (machine.state === "offline" ? `offline, last seen ${ago(machine.last_seen, Date.now() / 1000)}` : null);

// A node's line under Nodes: its slots and priority, as edited.
export function nodeWords(machine: Machine, read: NodeRead | undefined): string {
  const gone = offline(machine);
  if (gone) return gone;
  const view = read?.view;
  const draft = read?.draft ?? {};
  const slots = view ? rowOf(view, draft, "slots").yours ?? machine.slots : machine.slots;
  const priority = view ? rowOf(view, draft, "priority").yours : machine.priority;
  return `${plural(slots, "slot")}, ${priorityLabel(priority)}`;
}

// A node's line under Storage: the space it may use and whether it cleans up by itself.
export function storageWords(machine: Machine, read: NodeRead | undefined): string {
  const view = read?.view;
  if (!view?.current) return offline(machine) ?? "Reading";
  if (typeof view.current.keep_free !== "string") return "Takes no disk settings";
  const draft = read?.draft ?? {};
  const most = rowOf(view, draft, "max_size").yours;
  const auto = rowOf(view, draft, "auto_clean").yours;
  const size = most === undefined || most === null ? null : most === OFF ? "No limit" : sizeLabel(most);
  const clean = auto === null || auto === undefined ? null : auto ? "cleans up on its own" : "cleans up when asked";
  return [size, clean].filter(Boolean).join(", ") || "Set as suggested";
}

// The top line of Nodes or Storage with more than one node: how many, and what waits.
export function nodesWords(count: number, pending: number): string {
  return `${plural(count, "node")}${pending ? `, ${plural(pending, "change")} pending` : ""}`;
}

export function ciWords(body: GateBody | null, draft: Record<string, string>): string {
  if (!body) return "Reading";
  const base = (draft[""] ?? body.default.mode) as "smart" | "standard";
  const other = base === "smart" ? "standard" : "smart";
  const own = body.projects.filter((p) => (draft[p.project] ?? (p.from === "project" ? p.mode : "default")) === other).length;
  return `${MODE_WORD[base]}${own ? `, ${plural(own, "project")} on ${MODE_WORD[other]}` : ""}`;
}

// Retiring by itself: "After 30 days", or "Off"; an unsaved choice is what the line says.
export function retiringWords(auto: { days: number; include_kept: boolean } | null, draft: { days?: number; include_kept?: boolean }): string {
  if (!auto) return "Reading";
  const days = draft.days ?? auto.days, include = draft.include_kept ?? auto.include_kept;
  return days ? `After ${days} days${include ? ", kept files too" : ""}` : "Off";
}
