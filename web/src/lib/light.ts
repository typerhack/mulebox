// Light jobs in the words of the Settings window (M16.18; the server: dashboard/light_api.py).
// mulebox finds them by what their past runs used; a person only makes exceptions: a node without
// its light place, or a job that always takes a slot.

import type { Maker } from "./gate";
import { plural } from "./format";
import type { Job } from "./types";

export interface LightName { project: string; job: string; kind: "job" | "runner"; workflow: string | null }
export interface LightJob extends LightName {
  light: boolean;
  slot: boolean;              // a person made it always take a slot
  code: "light" | "busy" | "unseen" | "counting" | "no_workflow" | string;
  text: string;               // the coordinator's words (coordinator/light_words.py)
  runs: number;
  need: number;
  cores?: number | null;
  memory?: number | null;
  usual_s?: number | null;
  held_s?: number | null;     // how long it ran in the last `days`
}
export interface LightNode { name: string; on: boolean; can: boolean; job_id: string | null }
export interface LightChange { at: number; by?: Maker | null; origin?: string | null; on: string[]; off: string[]; slot: LightName[]; auto: LightName[] }
export interface LightBody {
  nodes: LightNode[]; off: string[]; jobs: LightJob[]; changes: LightChange[];
  version: string; need: number; cores: number; days: number; now: number;
}

export const isLight = (body: unknown): body is LightBody =>
  typeof body === "object" && body !== null && Array.isArray((body as LightBody).nodes) && Array.isArray((body as LightBody).off)
  && Array.isArray((body as LightBody).jobs);

export const keyOf = (name: LightName) => JSON.stringify([name.project, name.job, name.kind, name.workflow ?? null]);
export const nameOf = (key: string): LightName | null => {
  try {
    const [project, job, kind, workflow] = JSON.parse(key) as [string, string, LightName["kind"], string | null];
    return project && job ? { project, job, kind, workflow } : null;
  } catch {
    return null;
  }
};
export const saidName = ({ project, job, kind, workflow }: LightName): LightName => ({ project, job, kind, workflow });

// The name a job goes by here, or null for a GitHub run whose workflow is not known.
export function lightNameOf(job: Job): LightName | null {
  if (!job.project || !job.job) return null;
  if (job.kind === "runner") return job.workflow ? { project: job.project, job: job.job, kind: "runner", workflow: job.workflow } : null;
  return job.kind === "job" ? { project: job.project, job: job.job, kind: "job", workflow: null } : null;
}

const place = (name: LightName) => `${name.project.replace("__", "/")} / ${name.job}`;

// The category's state in the list: "3 jobs beside the slots", "Off".
export function lightWords(body: LightBody | null, off: string[], slots: string[]): string {
  if (!body) return "Reading";
  if (!body.nodes.some((node) => node.can && !off.includes(node.name))) return "Off";
  const light = body.jobs.filter((job) => job.light && !slots.includes(keyOf(job))).length;
  return light ? `${plural(light, "job")} beside the slots` : "On, none found yet";
}

// What a change did: "Turned off for build-1; always a slot for example-app / scan".
export function lightChangeText(change: LightChange): string {
  const said = [
    change.on.length && `turned on for ${change.on.join(", ")}`, change.off.length && `turned off for ${change.off.join(", ")}`,
    change.slot.length && `always a slot for ${change.slot.map(place).join(", ")}`,
    change.auto.length && `left to mulebox again: ${change.auto.map(place).join(", ")}`,
  ].filter(Boolean).join("; ");
  return said ? said[0].toUpperCase() + said.slice(1) : "Changed nothing";
}
