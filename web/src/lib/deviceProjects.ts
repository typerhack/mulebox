// A device's projects on the Remote access page (M36, option C of docs/design-system/m36/permission.html):
// every project the node knows and every one on the device's list, those it used from away lately
// first, then by name, so a row never moves when a switch in it does.

import { ago, plural } from "./format";
import type { Device, KnownProject } from "./remote";

export interface ProjectRow { name: string; on: boolean; compose: boolean; at: number | null; says: string }
export type Show = "all" | "on" | "compose" | "off";
export const FIRST_ROWS = 8;

export const byName = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true });

export function projectRows(device: Device, known: KnownProject[], now: number, node = false): ProjectRow[] {
  const mine = device.projects ?? [], compose = device.compose ?? [];
  const seen = new Map(known.map((project) => [project.name, project]));
  return [...new Set([...known.map((project) => project.name), ...mine])].map((name) => {
    const project = seen.get(name), at = (node ? project?.last_run : project?.away?.[device.name]) ?? null;
    return { name, on: mine.includes(name), compose: compose.includes(name), at,
             says: at ? ago(at, now) : node ? "no run yet" : "never from away" };
  }).sort((a, b) => (b.at ?? 0) - (a.at ?? 0) || byName(a.name, b.name));
}

const IS: Record<Show, (row: ProjectRow) => boolean> = {
  all: () => true, on: (row) => row.on, compose: (row) => row.compose, off: (row) => !row.on };

export function found(rows: ProjectRow[], show: Show, typed: string): ProjectRow[] {
  const text = typed.trim().toLowerCase();
  return rows.filter((row) => IS[show](row) && row.name.toLowerCase().includes(text));
}

export function choices(rows: ProjectRow[], node = false): { value: Show; label: string }[] {
  const count = (show: Show) => rows.filter(IS[show]).length;
  return [{ value: "all", label: `All ${count("all")}` }, { value: "on", label: `Allowed ${count("on")}` },
          ...(node ? [] : [{ value: "compose" as const, label: `Compose ${count("compose")}` }]),
          { value: "off", label: `Not allowed ${count("off")}` }];
}

// "5 projects, compose for 2", or what a node in another place runs.
export function mayWords(device: Device, node = false): string {
  if (!device.projects?.length) return "No project yet";
  const count = plural(device.projects.length, "project"), compose = device.compose?.length ?? 0;
  return node ? `Runs ${count}` : `${count}, ${compose ? `compose for ${compose}` : "no compose"}`;
}
