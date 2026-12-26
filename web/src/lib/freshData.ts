// Data projects keep fresh, in the words of the Settings window (M16.23; the node's report:
// common/fresh_data.py). It comes with the machines the page already hears of: each row's `fresh_data`,
// one line per project and name on that node, and `data_off`, what the owner switched off for every node.

import { bytes, dayTime, plural } from "./format";
import type { Machine } from "./types";

export interface FreshRow {
  project: string; name: string;
  fetch: string;                 // the project's command
  every_s: number; max_age_s: number;
  copy_at: number | null;        // when the copy in use was fetched
  size: number | null; took_s: number | null;
  due_at: number | null;         // when the node fetches it next, a retry included
  used_at: number | null;        // when a run last asked for it
  failed: { at: number; tries: number; why: string } | null;
  fetching_since: number | null;
  asked: boolean;                // Fetch now was pressed and the node has yet to start
}

export type FreshState = "old" | "failed" | "none" | "fetching" | "waiting" | "fresh" | "off" | "offline";
export interface FreshCopy { node: string; row: FreshRow; state: FreshState; age: number | null; online: boolean; heard: number | null }
export interface FreshEntry { key: string; project: string; name: string; off: boolean; row: FreshRow | null; copies: FreshCopy[] }

export const keyOf = (project: string, name: string) => `${project}/${name}`;
export const projectName = (project: string) => project.replace("__", "/");

// "40m", "2h 10m", "1d 7h": an age or a wait, short enough for a row.
export function span(seconds: number): string {
  const min = Math.max(0, Math.floor(seconds / 60)), h = Math.floor(min / 60), d = Math.floor(h / 24);
  if (d) return h % 24 ? `${d}d ${h % 24}h` : `${d}d`;
  if (h) return min % 60 ? `${h}h ${String(min % 60).padStart(2, "0")}m` : `${h}h`;
  return min ? `${min}m` : "under a minute";
}

export function stateOf(row: FreshRow, off: boolean, online: boolean, now: number): FreshState {
  if (!online) return "offline";
  if (row.fetching_since !== null) return "fetching";
  if (row.asked) return "waiting";
  if (off) return "off";
  if (row.copy_at === null) return row.failed ? "failed" : "none";
  if (now - row.copy_at > row.max_age_s) return "old";
  if (row.failed) return "failed";
  return row.due_at !== null && row.due_at <= now ? "waiting" : "fresh";
}

// What is kept fresh, by project and name, each with its nodes. `off`: as the viewer sees the switches;
// `stored`: what is switched off now, shown also with no copy left (`row` null), so it can be switched on again.
export function entriesOf(machines: Machine[], off: ReadonlySet<string>, now: number, stored: [string, string][] = []): FreshEntry[] {
  const found = new Map<string, FreshEntry>();
  for (const [project, name] of stored) {
    const key = keyOf(project, name);
    found.set(key, { key, project, name, off: off.has(key), row: null, copies: [] });
  }
  for (const machine of machines) {
    for (const row of machine.fresh_data ?? []) {
      const key = keyOf(row.project, row.name), online = machine.state !== "offline";
      const entry = found.get(key) ?? { key, project: row.project, name: row.name, off: off.has(key), row, copies: [] };
      // Nodes can hold different versions of an entry; the head shows the one a run asked for last.
      if (!entry.row || (row.used_at ?? 0) > (entry.row.used_at ?? 0)) entry.row = row;
      entry.copies.push({ node: machine.name, row, online, heard: machine.last_seen ?? null,
        state: stateOf(row, entry.off, online, now), age: row.copy_at === null ? null : Math.max(0, now - row.copy_at) });
      found.set(key, entry);
    }
  }
  return [...found.values()].sort((a, b) => a.project.localeCompare(b.project) || a.name.localeCompare(b.name));
}

export const NAMES: Record<FreshState, string> = {
  old: "too old", failed: "failed", none: "no copy yet", fetching: "fetching", waiting: "due", fresh: "fresh", off: "off", offline: "on an offline node",
};
const ORDER: FreshState[] = ["old", "failed", "none", "fetching", "waiting", "fresh", "off", "offline"];

// The line of counts on top, the worst first, by copy.
export function counts(entries: FreshEntry[]): [FreshState, number][] {
  const all = entries.flatMap((entry) => entry.copies);
  return ORDER.map((state): [FreshState, number] => [state, all.filter((copy) => copy.state === state).length]).filter(([, n]) => n > 0);
}

export function totalWords(entries: FreshEntry[]): string {
  const copies = entries.flatMap((entry) => entry.copies), nodes = [...new Set(copies.map((copy) => copy.node))];
  return `${bytes(copies.reduce((sum, copy) => sum + (copy.row.size ?? 0), 0))} on ${nodes.length === 1 ? nodes[0] : plural(nodes.length, "node")}`;
}

// The category's state in the list: "5 kept fresh, 2 need a look".
export function freshWords(machines: Machine[] | null, off: ReadonlySet<string>, now: number, stored: [string, string][] = []): string {
  if (!machines) return "Reading";
  const entries = entriesOf(machines, off, now, stored);
  if (!entries.length) return "Nothing kept fresh";
  const look = entries.filter((entry) => entry.copies.some((copy) => copy.state === "old" || copy.state === "failed")).length;
  const on = entries.filter((entry) => !entry.off).length;
  return [on ? `${on} kept fresh` : "All switched off", look && `${look} need${look === 1 ? "s" : ""} a look`].filter(Boolean).join(", ");
}

const tries = (n: number) => (n > 1 ? `, ${n} times in a row` : "");
const again = (row: FreshRow, now: number) => (row.due_at === null ? "" : row.due_at <= now ? " Tries again soon." : ` Tries again in ${span(row.due_at - now)}.`);

// What stands beside a copy: the fact in bold, then what runs get and what the node does next.
export function sentence({ row, state, node, heard, age }: FreshCopy, now: number): { bold: string; rest: string; why: string | null } {
  const copied = row.copy_at === null ? "" : dayTime(row.copy_at, now), why = row.failed?.why || null;
  const alone = "Each run fetches it itself, and fails if it cannot.";
  switch (state) {
    case "offline": return { bold: `${node} is offline.`, rest: heard ? `As last heard, ${dayTime(heard, now)}.` : "As last heard.", why: null };
    case "fetching": return { bold: "Fetching now", rest: `for ${span(now - (row.fetching_since ?? now))}. ${copied && (age ?? 0) <= row.max_age_s ? `Runs read the copy from ${copied} until it is done.` : "A run that needs it meanwhile waits for it."}`, why: null };
    case "waiting": return row.asked ? { bold: "Asked for.", rest: "The node starts it once it is done with what it fetches now.", why: null }
      : { bold: "Due.", rest: "The node fetches it when it is quiet, after an hour in any case, one thing at a time.", why: null };
    case "off": return { bold: "Switched off.", why: null, rest: age === null ? alone
      : age > row.max_age_s ? `The copy is too old to use. ${alone}` : `Runs read this copy for ${span(row.max_age_s - age)} more, then each fetches it itself.` };
    case "none": return { bold: "No copy yet.", rest: "The node fetches it when it is quiet. A run that needs it sooner fetches it itself.", why: null };
    case "old": return { bold: "Too old:", rest: `the project allows ${span(row.max_age_s)}. ${alone}${row.failed ? again(row, now) : ""}`, why };
    case "failed": return { bold: "The last fetch failed", why,
      rest: `${dayTime(row.failed?.at ?? now, now)}${tries(row.failed?.tries ?? 1)}. ${copied ? `Runs still read the copy from ${copied}.` : `There is no copy yet. ${alone}`}${again(row, now)}` };
    default: return { bold: "", rest: row.due_at === null ? "Fresh." : `Fetches again in ${span(row.due_at - now)}.`, why: null };
  }
}
