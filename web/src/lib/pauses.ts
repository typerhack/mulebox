// Every pause in force, as the queue snapshot carries it (coordinator/pauses.py; docs/design.md,
// Pauses say who and why): a whole-node stop for an upgrade, an upgrade or a restart of the
// services waiting or under way,
// a hold on a node, a draining machine, a paused project and a paused job. Each says who asked
// (`by`, or the ready sentence `who`), why, since when and until when. Here: the words its notice
// says for each, and what Resume does for it (docs/design-system/pauses/, option A).

import { clockTime, jobName, plural, shortId } from "./format";
import type { Job, Machine, QueueSnapshot } from "./types";

export type PauseKind = "node" | "upgrade" | "restart" | "hold" | "machine" | "project" | "job";
export interface PauseBy { agent?: string; session?: string; machine?: string; from?: string; person?: string }
export interface Pause {
  kind: PauseKind | string;
  target: string;
  who?: string | null;          // "Claude Code (session 7f3a91c2) on alice-mac, from example-tool", or "someone"
  by?: PauseBy | null;
  why?: string | null;
  at?: number | null;
  until?: number | null;
  job_id?: string;              // upgrade, restart and hold
  state?: string;               // upgrade, restart, hold and job
  jobs?: number;                // upgrade and restart: the jobs running on its node, which it waits for
  holds?: string;               // hold: "the whole node", "1 slot"
  project?: string;             // job
}

export const pausesOf = (snapshot: QueueSnapshot | null) => snapshot?.pauses ?? [];
export const keyOf = (p: Pause) => `${p.kind}:${p.job_id ?? p.target}`;

// Who asked, in a word: the agent or person that named itself, else the snapshot's sentence.
export const askerOf = (p: Pause) => p.by?.agent || p.by?.person || p.who || "someone";
export const isAgent = (p: Pause) => Boolean(p.by?.agent);
const running = (p: Pause) => p.state === "running" || p.state === "starting";

function jobOf(p: Pause, snapshot: QueueSnapshot | null): Job | undefined {
  const id = p.job_id ?? (p.kind === "job" ? p.target : null);
  return id ? [...(snapshot?.running ?? []), ...(snapshot?.queued ?? [])].find((j) => j.job_id === id) : undefined;
}

// What is paused, as the line's bold head.
export function pauseTitle(p: Pause, snapshot: QueueSnapshot | null, machines: Machine[]): string {
  switch (p.kind) {
    case "node": return "Every node is stopped for an upgrade";
    case "upgrade": return running(p) ? `${p.target} is upgrading` : `An upgrade of ${p.target} ${waitsFor(p)}`;
    case "restart": return running(p) ? `${p.target} is restarting its services` : `A restart of ${p.target} ${waitsFor(p)}`;
    case "hold": return running(p) ? `${p.target} is held (${p.holds ?? "the whole node"})` : `A hold of ${p.target} waits in line`;
    case "machine": {
      const busy = machines.find((m) => m.name === p.target)?.jobs.length;
      return `${p.target} is ${busy ? "draining" : "paused"}`;
    }
    case "project": return `${p.target} is paused`;
    case "job": {
      const job = jobOf(p, snapshot);
      return `${job ? jobName(job) : `${p.project ?? "A job"} (${shortId({ job_id: p.target })})`} is paused`;
    }
    default: return `${p.target} is paused`;
  }
}

// "waits for 1 job" while jobs run on its node, else "waits in line" (it waits for its turn).
const waitsFor = (p: Pause) => (p.jobs ? `waits for ${plural(p.jobs, "job")}` : "waits in line");

// The asker's own words, quoted, or a plain fact the coordinator wrote (an upgrade's version, a
// restart's services).
export const whyQuoted = (p: Pause) => p.kind !== "upgrade" && p.kind !== "restart" && p.kind !== "node";
// A whole-node stop says "an upgrade" when nobody gave a reason: its title says so already.
export const whyShown = (p: Pause) => (p.kind === "node" && p.why === "an upgrade" ? null : p.why ?? null);

// The coordinator's own sentence, as a sentence: "it installs ..." reads "It installs ....".
const sentence = (text: string) => `${text.charAt(0).toUpperCase()}${text.slice(1)}${/[.!?]$/.test(text) ? "" : "."}`;

// What the pause does to the work, after the who row.
export function pauseEffect(p: Pause, snapshot: QueueSnapshot | null): string {
  return sentence(effectOf(p, snapshot));
}
function effectOf(p: Pause, snapshot: QueueSnapshot | null): string {
  switch (p.kind) {
    case "node": return "Running jobs finish; nothing new starts on any node until the upgrade is done.";
    case "upgrade": return running(p) ? `${p.target} takes jobs again once it is done.`
      : jobOf(p, snapshot)?.waiting_for ?? `It installs once the jobs running on ${p.target} end; nothing new starts there meanwhile.`;
    case "restart": return running(p) ? `${p.target} takes jobs again once its services are back.`
      : jobOf(p, snapshot)?.waiting_for ?? `It restarts once the jobs running on ${p.target} end; nothing new starts there meanwhile.`;
    case "hold": return running(p) ? (p.holds && p.holds !== "the whole node" ? "The other slots keep running jobs."
      : `Nothing starts on ${p.target} meanwhile.`) : jobOf(p, snapshot)?.waiting_for ?? "It takes the node when its turn comes.";
    case "machine": return "Its running jobs finish. It takes no new job.";
    case "project": {
      const waiting = (snapshot?.queued ?? []).filter((j) => j.kind === "job" && j.project === p.target).length;
      return waiting ? `${plural(waiting, "job")} ${waiting === 1 ? "waits" : "wait"} for it.` : "No job waits for it.";
    }
    case "job": return running(p) ? "It is frozen where it runs, and goes on when resumed." : "It keeps its place in line.";
    default: return "";
  }
}

// "since 14:02, ends by itself at 14:32"
export function timeText(p: Pause): string | null {
  const parts = [p.at ? `since ${clockTime(p.at)}` : null, p.until ? `ends by itself at ${clockTime(p.until)}` : null];
  return parts.filter(Boolean).join(", ") || null;
}

// How a pause is lifted: from this page (`action`), or only by a command (`command`); an
// upgrade or a whole-node stop is not lifted at all.
export interface Lift { action: "machine" | "job" | "hold" | "project" | null; command: string | null; word: string; keep: string; go: string }
export function liftOf(p: Pause): Lift | null {
  const id = p.job_id ?? p.target;
  switch (p.kind) {
    case "machine": return { action: "machine", command: `mulebox machine resume ${p.target}`, word: "Resume", keep: "Keep paused", go: "Resume now" };
    case "job": return { action: "job", command: `mulebox resume ${p.target}`, word: "Resume", keep: "Keep paused", go: "Resume now" };
    case "hold": return { action: "hold", command: `mulebox release ${id}`, word: "Release", keep: "Keep hold", go: "Release now" };
    case "project": return { action: "project", command: `mulebox project resume ${p.target}`, word: "Resume", keep: "Keep paused", go: "Resume now" };
    default: return null;
  }
}

// The second question, naming whose pause it ends.
export function askText(p: Pause, title: string): string {
  const who = askerOf(p), reason = p.why ? "" : " and gave no reason";
  const busy = isAgent(p) ? " and may still be at it" : "";
  switch (p.kind) {
    case "machine": return `Let ${p.target} take jobs again now? ${who} set it to drain${reason}${busy}.`;
    case "job": return `Resume ${title.replace(/ is paused$/, "")} now? ${who} paused it${reason}${busy}. It starts when a slot is free.`;
    case "hold": return `Release ${p.target} now? ${who} holds it${busy}. What waits for it can start.`;
    case "project": return `Let ${p.target} start jobs again now? ${who} paused it${reason}${busy}.`;
    default: return "";
  }
}

export function doneText(p: Pause): string {
  if (p.kind === "machine") return `Resumed. ${p.target} takes jobs again.`;
  if (p.kind === "hold") return `Released. What waits for ${p.target} can start.`;
  if (p.kind === "project") return `Resumed. ${p.target} starts jobs again.`;
  return "Resumed. The job starts when a slot is free.";
}

// The pause on a machine's row in the Machines box: its drain, with the sentence for the tooltip.
export function machinePause(pauses: Pause[], name: string): { pause: Pause; text: string } | null {
  const pause = pauses.find((p) => p.kind === "machine" && p.target === name);
  if (!pause) return null;
  const time = pause.until ? `, until ${clockTime(pause.until)}` : "";
  const why = pause.why ? `: "${pause.why}".` : ". No reason given.";
  return { pause, text: `Paused by ${pause.who || askerOf(pause)}${time}${why}` };
}

// Whether a waiting job is held back by a pause: its own, or its project's.
export const pausedBy = (job: Job, pauses: Pause[]) => pauses.find((p) =>
  (p.kind === "job" && p.target === job.job_id) || (p.kind === "project" && p.target === job.project)) ?? null;
