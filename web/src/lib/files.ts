// The files a job kept for `mulebox fetch` (docs/design.md, Files back; coordinator/files.py).
// A row in a list has the counts only; a job's page has its `keep:` entries, what was left
// out and why ("path: why", the first 50), and the pack: how long it stays and whether it is
// still on the node. The worker does not say how many files each entry gave, so nothing here
// makes that up: an entry reads "nothing" with its reason, "kept", or names what it left out.

import { bytes, plural } from "./format";
import type { JobDetail } from "./types";

export interface FilesKept {
  count?: number | null;
  bytes?: number | null;
  left_out?: string[] | null;
  left_out_count?: number | null;
  packed?: boolean | null;
}
// `retired_at`: the pack was removed when the project was retired (M33.4).
export interface FilesPack { days: number; until: number; bytes: number | null; retired_at?: number | null }

export type LeftKind = "cap" | "none" | "link" | "other";
export interface LeftOut { path: string; why: string; kind: LeftKind }
export interface EntryRow {
  entry: string;
  gave: "nothing" | "kept" | "some" | "unknown";  // some: files of it were left out
  left: LeftOut[];
}
export interface FilesView {
  count: number;
  size: string;
  note: string;                  // the panel's note: "23 kept, 187.3 MB"
  entries: EntryRow[];
  others: LeftOut[];             // left out, of no entry this page can tell
  unnamed: number;               // left out past the 50 the result names
  pack: "wait" | "here" | "gone" | "lost" | "none" | "retired";  // retired: removed with its project (M33.4)
  retiredAt?: number | null;
  until: number | null;
  days: number | null;
  href: string;
  command: string;
}

const kindOf = (why: string): LeftKind => (why.startsWith("past keep_files_max") ? "cap"
  : why === "matches nothing" ? "none" : why.includes("link") ? "link" : "other");

// "path: why", as the worker writes it; no reason has ": " in it, so the last one divides.
export function leftOut(line: string): LeftOut {
  const at = line.lastIndexOf(": ");
  const [path, why] = at < 0 ? [line, ""] : [line.slice(0, at), line.slice(at + 2)];
  return { path, why, kind: kindOf(why) };
}

const bare = (entry: string) => entry.replace(/\/+$/, "");

// Whether a file's path is one a `keep:` entry asks for: the file, anything under the folder,
// or the pattern, where `*` stays inside a folder and `**` crosses them (common/keep_files.py).
export function covers(entry: string, path: string): boolean {
  const name = bare(entry);
  if (!name.includes("*")) return path === name || path.startsWith(`${name}/`);
  const pattern = name.split(/(\*\*\/|\*\*|\*)/).map((part) => (part === "**/" ? "(?:.*/)?" : part === "**" ? ".*"
    : part === "*" ? "[^/]*" : part.replace(/[.+?^${}()|[\]\\]/g, "\\$&"))).join("");
  return new RegExp(`^${pattern}(?:/.*)?$`).test(path);
}

export const filesSaid = (files: FilesKept) => {
  const count = files.count ?? 0, out = files.left_out_count ?? 0;
  return `${plural(count, "file")} kept, ${bytes(files.bytes ?? 0)}${out ? `; ${out} left out` : ""}`;
};

// Null for a job that asked to keep nothing.
export function filesView(job: JobDetail, now: number): FilesView | null {
  const keep = job.keep ?? [];
  if (!keep.length) return null;
  const files = job.files ?? null, pack = job.files_pack ?? null;
  const count = files?.count ?? 0;
  const named = (files?.left_out ?? []).map(leftOut);
  const unnamed = Math.max(0, (files?.left_out_count ?? 0) - named.length);
  const taken = new Set<LeftOut>();
  const entries = keep.map((entry): EntryRow => {
    // Said of the entry itself (it matches nothing, is a link, or was a file past the cap), or
    // of files it covers; "has more than ..." is of a folder that still gave files.
    const whole = named.filter((one) => bare(one.path) === bare(entry));
    const left = whole.length ? whole : named.filter((one) => !taken.has(one) && covers(entry, one.path));
    left.forEach((one) => taken.add(one));
    const nothing = whole.some((one) => !one.why.startsWith("has more than"));
    const gave = !files ? "unknown" : nothing ? "nothing" : left.length ? "some" : unnamed ? "unknown" : "kept";
    return { entry, gave: gave === "kept" && !count ? "unknown" : gave, left };
  });
  const finished = job.state === "finished";
  const state: FilesView["pack"] = !finished ? "wait" : !count ? "none"
    : pack && pack.bytes !== null ? "here" : pack?.retired_at ? "retired" : pack && now >= pack.until ? "gone" : "lost";
  return {
    count, size: bytes(files?.bytes ?? 0), entries, unnamed,
    note: !finished ? "when it ends" : count ? `${count} kept, ${bytes(files?.bytes ?? 0)}` : "none kept",
    others: named.filter((one) => !taken.has(one)),
    pack: state, until: pack?.until ?? null, days: pack?.days ?? null, retiredAt: pack?.retired_at ?? null,
    href: `/api/jobs/${encodeURIComponent(job.job_id)}/files.tar.gz`,
    command: `mulebox fetch ${job.job_id}`,
  };
}

// "8 Dec, 14:07" and "6 days left": when a pack goes.
export function untilText(until: number, now: number): { on: string; left: string } {
  const on = new Date(until * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const gap = Math.max(0, until - now), days = Math.floor(gap / 86400), hours = Math.floor(gap / 3600);
  return { on, left: days ? `${plural(days, "day")} left` : hours ? `${plural(hours, "hour")} left` : "under an hour left" };
}
