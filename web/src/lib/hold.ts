// A person's hold on a node (docs/design.md, Holding a node; coordinator/node_hold.py): a queue
// row of kind `hold`, pinned to its node. It waits in line like a job and, once it has the
// node, takes some of its slots or all of them until it is released or its time is up.

import { Bot, Hand } from "lucide-react";

import { clockTime, duration, plural } from "./format";
import type { Job, Machine } from "./types";

export interface Hold {
  slots: number;                 // 0: the whole node
  agent?: string | null;         // the agent that asked for it; none: a person's
  for_s?: number | null;         // `--for`: the longest it may hold
  until?: number | null;         // once it holds: when the node goes back at the latest
  quiet_since?: number | null;   // its dev machine stopped renewing it then,
  quiet_s?: number | null;       // that long before the snapshot,
  ends_at?: number | null;       // and the hold ends by itself then
}
// On a machine's row: who holds slots there, and until when at most.
export interface HeldBy { job_id: string; client?: string | null; until?: number | null }

export const isHold = (job: Pick<Job, "kind">) => job.kind === "hold";
export const holder = (job: Pick<Job, "client">) => job.client || "a dev machine";
// A hold's icon: the agent's when an agent asked for it, else a person's hand.
export const holdIcon = (job: Pick<Job, "hold">) => (job.hold?.agent ? Bot : Hand);
export const holdNode = (job: Job) => job.pinned_worker ?? job.worker ?? "its node";
export const holdWhat = (job: Job) => (job.hold?.slots ? plural(job.hold.slots, "slot") : "the whole node");

// "2h", "1h 30m", "45m": the `--for` of a hold, which is whole minutes.
export function forText(seconds: number | null | undefined): string | null {
  if (!seconds) return null;
  const minutes = Math.round(seconds / 60), h = Math.floor(minutes / 60), m = minutes % 60;
  return [h && `${h}h`, m && `${m}m`].filter(Boolean).join(" ") || null;
}

// The time a held node has used of its limit, in percent, and what is left of it. `spent` is
// the seconds since it took the node, ticking in the viewer. Null before it holds.
export function holdTime(job: Job, spent: number): { used: number; left: number } | null {
  const total = job.hold?.for_s;
  if (!total || !job.started_at) return null;
  return { used: Math.min(100, (spent / total) * 100), left: Math.max(0, total - spent) };
}

// A hold whose dev machine went quiet ends by itself: said in the warning colour until it does.
// `age`: seconds since the snapshot that carried `quiet_s`.
export function quietText(job: Job, age: number): string | null {
  const hold = job.hold;
  if (!hold || typeof hold.quiet_s !== "number") return null;
  const quiet = hold.quiet_s + age;
  const ends = typeof hold.ends_at === "number" && typeof hold.quiet_since === "number"
    ? Math.max(0, hold.ends_at - hold.quiet_since - quiet) : null;
  return `No word from ${holder(job)} for ${duration(quiet)}.`
    + (ends === null ? "" : ` The hold ends in ${duration(ends)} unless it answers.`);
}

// What a held node goes on doing, under the card's meter.
export const holdNote = (job: Job) => (job.hold?.slots
  ? "The other slots keep running jobs." : `Nothing starts on ${holdNode(job)} meanwhile.`);

export function heldText(m: Pick<Machine, "held" | "held_slots" | "slots">): string | null {
  if (!m.held_slots) return null;
  const who = m.held?.client ? ` by ${m.held.client}` : "";
  const until = m.held?.until ? ` until ${clockTime(m.held.until)} at most` : "";
  return `${m.held_slots >= m.slots ? "Held" : `${plural(m.held_slots, "slot")} held`}${who}${until}`;
}
