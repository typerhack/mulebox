// Retired projects (M33.4; docs/design.md, Retired projects; the server: dashboard/retired_api.py),
// without React: the replies' shapes, the requests, and the words each part of a retirement is
// said in. A retirement is a record of its own; its cleanup runs on each node, so each node's part
// is told as it is: freed, waiting for the node, or not done there (an older node), never counted
// as freed before the node said so. Docker images stay (the owner, 2026-12-16).

import { getJson, post } from "./api";
import { bytes, plural } from "./format";
import type { Maker } from "./gate";

export type NodeState = "pending" | "running" | "done" | "failed" | "cancelled" | "unsupported";
export interface NodePart { node: string; state: NodeState; freed: number | null; at: number | null; error: string | null }
export interface Retirement {
  id: number;                         // the generation
  project: string;
  why: string | null;
  by: Maker | null;
  origin: string;                     // "dashboard", "owner", "device <name>" or "auto"
  at: number;
  ended_at: number | null;
  ended_how: "hand" | "job" | null;
  ended_job: string | null;
  ended_origin: string | null;
  jobs: number;
  kept_files: { jobs: number; bytes: number };
  snapshot_bytes: number;
  freed: number;
  nodes: NodePart[];
  left?: Left[];  // what the coordinator could not remove: not freed, tried again within the hour
}
export interface Left { what: "last snapshot" | "kept files"; job_id?: string; error: string }
export interface AutoNext { project: string; last_job_at: number | null; due_at: number; kept_files: number; warned: boolean }
export interface Auto { days: number; include_kept: boolean; warn_days: number; next: AutoNext[] }
// `next_before`: past retirements go a page at a time; every one in force is always on the first.
// `totals` count every retirement, not only the pages read.
export interface Totals { retirements: number; in_force: number; freed: number }
export interface RetiredBody { editable: boolean; retired: string[]; retirements: Retirement[]; auto: Auto; next_before?: number | null; totals?: Totals }

export interface PreviewNode { node: string; online: boolean; supported: boolean; bytes: number | null; folders: number; caches: number }
export interface Preview {
  project: string;
  blockers: string[];
  nodes: PreviewNode[];
  snapshot_bytes: number;
  kept_files: { jobs: number; bytes: number };
  total_bytes: number;
  jobs: number;
  stays: { images: boolean; shared: string[] };
  twins?: string[];  // names differing only in case: the same folders on a case-insensitive disk
}

export const AUTO_DAYS = [0, 15, 30, 60] as const;

const enc = encodeURIComponent;
export const readRetired = (before?: number) => getJson<RetiredBody>(before ? `/api/retired?before=${before}` : "/api/retired");
export const readPreview = (project: string) => getJson<Preview>(`/api/retired/preview?project=${enc(project)}`);
export const sendRetire = (project: string, reason: string) =>
  post<{ retirement: Retirement }>("/api/retired/retire", { project, ...(reason.trim() ? { reason: reason.trim() } : {}) });
export const sendBack = (project: string) => post<{ retirement: Retirement }>("/api/retired/back", { project });
export const sendKeepHere = (project: string) => post<{ auto: Auto }>("/api/retired/keep", { project });
export const sendAuto = (days: number, includeKept: boolean) => post<{ auto: Auto }>("/api/retired/auto", { days, include_kept: includeKept });

export const current = (body: RetiredBody | null) => (body?.retirements ?? []).filter((r) => r.ended_at === null);
export const isRetired = (body: { retired?: string[] } | null | undefined, project: string | null | undefined) =>
  Boolean(project && body?.retired?.includes(project));
// A list without the projects retired now: the everyday views' lists.
export const notRetired = <T,>(items: T[], retired: string[] | undefined, nameOf: (item: T) => string | null | undefined) =>
  (retired?.length ? items.filter((item) => !retired.includes(nameOf(item) ?? "")) : items);

// Who retired it: an agent's key, the dashboard, the owner's terminal, or mulebox by itself.
export type WhoKind = "agent" | "dashboard" | "terminal" | "auto";
export function whoOf(origin: string | null, by: Maker | null): { kind: WhoKind; text: string } {
  if (origin === "auto") return { kind: "auto", text: "mulebox, by itself" };
  if (origin === "dashboard") return { kind: "dashboard", text: "the dashboard" };
  if (origin?.startsWith("device ") || by?.agent) {
    const device = origin?.startsWith("device ") ? origin.slice(7) : by?.machine;
    return { kind: "agent", text: by?.agent ? `${by.agent}${device ? ` on ${device}` : ""}` : `a key of ${device ?? "a dev machine"}` };
  }
  return { kind: "terminal", text: by?.machine ? `the terminal on ${by.machine}` : "the owner's terminal" };
}

// One node's part, in words, and whether it counts as freed.
export function nodeWords(part: NodePart): { text: string; done: boolean; tone: "passed" | "queued" | "warning" | "quiet" } {
  switch (part.state) {
    case "done": return { text: `${part.node}: ${bytes(part.freed ?? 0)} freed`, done: true, tone: "passed" };
    case "running": return { text: `${part.node}: removing now`, done: false, tone: "queued" };
    case "pending": return { text: `${part.node}: cleaned when it is back online`, done: false, tone: "queued" };
    case "unsupported": return { text: `${part.node}: runs an older mulebox, its files stay`, done: false, tone: "warning" };
    case "failed": return { text: `${part.node}: not cleaned${part.error ? `, ${part.error}` : ""}`, done: false, tone: "warning" };
    default: return { text: `${part.node}: not cleaned, brought back first`, done: false, tone: "quiet" };
  }
}

// What a retirement removed besides the nodes' folders, said once: "2 kept files, its last snapshot".
export function extrasText(r: Pick<Retirement, "kept_files" | "snapshot_bytes">): string {
  const parts = [r.kept_files.jobs ? `kept files of ${plural(r.kept_files.jobs, "job")}` : "",
                 r.snapshot_bytes ? "its last snapshot" : ""].filter(Boolean);
  return parts.join(", ");
}

// The projects the rule will retire, soonest first: never one it skips (kept files while the rule
// leaves them), whatever a reply holds, so the words and the setting always agree.
export function dueNext(auto: Auto | null | undefined): AutoNext[] {
  if (!auto?.days) return [];
  return auto.next.filter((n) => auto.include_kept || !n.kept_files).sort((a, b) => a.due_at - b.due_at);
}

// "after 30 days with no job", or off.
export const autoText = (auto: Auto | null | undefined) =>
  (!auto || !auto.days ? "Retires by itself: off." : `Retires by itself after ${plural(auto.days, "day")} with no job${auto.include_kept ? "" : ", unless it has kept files"}.`);

// What the coordinator could not remove, said per item: "Kept files of job-1 not removed: ...".
export const leftText = (e: Left) =>
  `${e.what === "kept files" ? `Kept files of ${e.job_id ?? "a job"}` : "Its last snapshot"} not removed on the coordinator: ${e.error}; tried again within the hour`;

// How a retirement ended.
export function endedText(r: Retirement): string | null {
  if (r.ended_at === null) return null;
  if (r.ended_how !== "job") return "Brought back by hand";
  return r.ended_job ? `Brought back by a new job, ${r.ended_job.slice(-6)}` : "Brought back by a new job";
}
