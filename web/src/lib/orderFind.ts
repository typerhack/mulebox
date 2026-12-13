// The levels as the Order window lists them (design-system/m33/order-2.html, option D): one
// list of everything a level can be given to, a project, a branch name or pattern, a GitHub
// workflow and every GitHub run, with what is set apart from what is not and one search over
// all of it. Normal is no rule, so "Set" lists only what has a level as edited.

import { repository } from "./format";
import { levelOf, projectGroups, projectNote, type LevelMap } from "./order";
import type { Job, Rules, RulesBody } from "./types";

export type LevelKind = "project" | "branch" | "workflow" | "github";
export type Section = "active" | "other" | "branches" | "workflows" | "github";

export interface LevelEntry {
  key: string;
  kind: LevelKind;
  map: LevelMap | null;     // null: the one level of every GitHub run
  name: string;             // as stored
  label: string;            // as shown
  note?: string;
  section: Section;
  value: number;            // as edited
  saved: number;            // as stored
  waits: string[];          // the names of its jobs waiting now, which the search reads too
}

export const SECTION_WORDS: Record<Section, string> = {
  active: "Active in the last 7 days", other: "Other projects", branches: "Branches",
  workflows: "GitHub workflows", github: "GitHub",
};
const KIND: Record<LevelMap, LevelKind> = { projects: "project", branches: "branch", workflows: "workflow" };
export const GITHUB_LABEL = "Every GitHub run";

// Every row there is, in the order of the full list: projects in use, the other projects, then
// the branches and workflows that have a level, then GitHub runs.
export function levelEntries(body: RulesBody, draft: Rules, queued: Job[], now: number): LevelEntry[] {
  const waits = new Map<string, string[]>();
  for (const job of queued) if (job.project) waits.set(job.project, [...(waits.get(job.project) ?? []), job.job ?? ""]);
  const counts = new Map([...waits].map(([project, jobs]) => [project, jobs.length]));
  const { flat, active, other } = projectGroups(body, draft, counts);
  const entry = (map: LevelMap, name: string, section: Section, more: Partial<LevelEntry> = {}): LevelEntry => ({
    key: `${KIND[map]} ${name}`, kind: KIND[map], map, name, label: name, section, waits: [],
    value: levelOf(draft[map], name), saved: levelOf(body.rules[map], name), ...more });
  const project = (section: Section) => (row: (typeof active)[number]) => entry("projects", row.name, section,
    { label: repository({ project: row.name }), note: projectNote(row, now, flat), waits: waits.get(row.name) ?? [] });
  const named = (map: "branches" | "workflows") =>
    [...new Set([...Object.keys(body.rules[map]), ...Object.keys(draft[map])])].map((name) => entry(map, name, map));
  return [
    ...active.map(project("active")), ...other.map(project("other")), ...named("branches"), ...named("workflows"),
    { key: "github", kind: "github", map: null, name: "github", label: GITHUB_LABEL, section: "github",
      note: "against jobs from dev machines", value: draft.github, saved: body.rules.github, waits: [] },
  ];
}

// Set: a level as edited that is not Normal. One just put back to Normal is not, though its
// level is still stored until Save.
export const isSet = (entry: LevelEntry) => entry.value !== 0;

const has = (text: string, query: string) => text.toLowerCase().includes(query);

// The rows to show: what is set, or all of it; with something typed, those of them whose
// name, shown name or waiting job has it. `keep`: rows that stay listed under "Set" though
// Normal now, the ones edited there since the view was opened, so a row does not leave from
// under the pointer or the focus.
export function shownEntries(entries: LevelEntry[], view: "set" | "all", typed: string, keep: ReadonlySet<string> = new Set()): LevelEntry[] {
  const query = typed.trim().toLowerCase();
  const listed = view === "set" ? entries.filter((entry) => isSet(entry) || keep.has(entry.key)) : entries;
  if (!query) return listed;
  return listed.filter((entry) => has(entry.label, query) || has(entry.name, query) || entry.waits.some((job) => has(job, query)));
}

// The waiting job a row was found by, when its own name does not hold what was typed.
export function foundBy(entry: LevelEntry, typed: string): string | null {
  const query = typed.trim().toLowerCase();
  if (!query || has(entry.label, query)) return null;
  return entry.waits.find((job) => has(job, query)) ?? null;
}

// A name cut around what was typed, to mark it: [before, hit, after], or null when not in it.
export function hitParts(label: string, typed: string): [string, string, string] | null {
  const query = typed.trim().toLowerCase(), at = query ? label.toLowerCase().indexOf(query) : -1;
  return at < 0 ? null : [label.slice(0, at), label.slice(at, at + query.length), label.slice(at + query.length)];
}

// What is not listed under "Set": how many projects have no level, said in the line under it.
export function restNote(entries: LevelEntry[]): string {
  const projects = entries.filter((entry) => entry.kind === "project" && !isSet(entry)).length;
  const github = entries.some((entry) => entry.kind === "github" && !isSet(entry));
  const parts = [projects && `${projects} ${projects === 1 ? "project" : "projects"}`, github && "every GitHub run"].filter(Boolean);
  return parts.length ? `Everything else is Normal: ${parts.join(", and ")}.` : "Everything else is Normal.";
}

// The rules with one row's level changed.
export function withLevel(rules: Rules, entry: Pick<LevelEntry, "map" | "name">, level: number): Rules {
  return entry.map ? { ...rules, [entry.map]: { ...rules[entry.map], [entry.name]: level } } : { ...rules, github: level };
}
