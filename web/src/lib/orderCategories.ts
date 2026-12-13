// The Order window's categories (design-system/m33/order-2.html, option D, the owner's pick):
// a list down the window's left side, in two groups that follow design.md's own split (a mode
// orders equals; a level says whose work matters, in every mode), each with its state in words,
// and a dot where an edit is not saved yet.

import { changeOf, levelOf } from "./order";
import type { LevelKind } from "./orderFind";
import { inForce, modeName, type SwitchName } from "./orderMode";
import type { Rules, RulesBody } from "./types";

export type Category = "order" | "rules" | "projects" | "branches" | "github";

export const GROUPS: { name: string; categories: Category[] }[] = [
  { name: "How equals are ordered", categories: ["order", "rules"] },
  { name: "Who goes first", categories: ["projects", "branches", "github"] },
];

export const NAMES: Record<Category, string> = {
  order: "Order", rules: "Rules", projects: "Projects", branches: "Branches", github: "GitHub runs",
};

// The level rows a category lists (lib/orderFind.ts); none for the two that order equals.
export const KINDS: Record<Category, LevelKind[]> = {
  order: [], rules: [], projects: ["project"], branches: ["branch"], github: ["github", "workflow"],
};

// Which stored fields each category edits, so its dot says where an unsaved edit is.
const FIELDS: Record<Category, string[]> = {
  order: ["mode", "quick_limit_s"],
  rules: ["aging_min", "quick_lane", "fair_turns", "shortest_first"],
  projects: ["projects"], branches: ["branches"], github: ["workflows", "github"],
};

export function unsaved(saved: Rules, draft: Rules): Set<Category> {
  const changed = new Set(Object.keys(changeOf(saved, draft)));
  return new Set((Object.keys(FIELDS) as Category[]).filter((category) => FIELDS[category].some((field) => changed.has(field))));
}

const setCount = (map: Record<string, number>) => Object.keys(map).filter((name) => levelOf(map, name) !== 0).length;
const setWords = (count: number) => (count ? `${count} set` : "none set");

// The second line of a category's entry: what it holds now, as edited.
export function stateOf(category: Category, draft: Rules, body: RulesBody): string {
  const modes = Boolean(body.modes && draft.mode);
  switch (category) {
    case "order": return modes ? modeName(draft.mode) ?? "Custom" : "Switches only";
    case "rules": {
      const names: SwitchName[] = modes ? ["quick_lane", "fair_turns", "shortest_first"] : ["fair_turns", "shortest_first"];
      const on = inForce(draft);
      return `${names.filter((name) => on[name]).length} of ${names.length} switches on`;
    }
    case "projects": return setWords(setCount(draft.projects));
    case "branches": return setWords(setCount(draft.branches));
    case "github": return setWords(setCount(draft.workflows) + (draft.github !== 0 ? 1 : 0));
  }
}
