// Light jobs in the words of the Settings window (M16.18, the owner's pick: option 2 of part 4 of
// docs/design-system/m16/light-place.html; the server: dashboard/light_api.py): each node's light
// place, the jobs the owner named with what their past runs say, and the jobs that would fit.

import type { Maker } from "./gate";
import { plural } from "./format";
import type { Job } from "./types";

export interface LightName { project: string; job: string; kind: "job" | "runner"; workflow: string | null }
export interface LightJob extends LightName {
  light: boolean;
  code: "light" | "busy" | "unseen" | "counting" | "no_workflow" | string;
  text: string;               // the coordinator's words (coordinator/light_words.py)
  runs: number;
  need: number;
  cores?: number | null;
  memory?: number | null;
  usual_s?: number | null;
  held_s?: number | null;     // how long it held a slot in the last `days`
}
export interface LightNode { name: string; on: boolean; can: boolean; job_id: string | null }
export interface LightChange { at: number; by?: Maker | null; origin?: string | null; on: string[]; off: string[]; added: LightName[]; removed: LightName[] }
export interface LightBody {
  nodes: LightNode[]; jobs: LightJob[]; fits: LightJob[]; changes: LightChange[];
  version: string; need: number; cores: number; days: number; now: number;
}

export const isLight = (body: unknown): body is LightBody =>
  typeof body === "object" && body !== null && Array.isArray((body as LightBody).nodes)
  && Array.isArray((body as LightBody).jobs) && Array.isArray((body as LightBody).fits);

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
const RUN = "run", GATE = "mulebox-gate";  // another command each time; CI's question of seconds

// The name a job goes by here, or null for one that cannot be named light.
export function lightNameOf(job: Job): LightName | null {
  if (!job.project || !job.job || job.job === GATE) return null;
  if (job.kind === "runner") return job.workflow ? { project: job.project, job: job.job, kind: "runner", workflow: job.workflow } : null;
  return job.kind === "job" && job.job !== RUN ? { project: job.project, job: job.job, kind: "job", workflow: null } : null;
}

const place = (name: LightName) => `${name.project.replace("__", "/")} / ${name.job}`;

// The category's state in the list: "On for 1 node, 3 jobs named".
export function lightWords(body: LightBody | null, nodes: number, jobs: number): string {
  if (!body) return "Reading";
  if (!nodes) return jobs ? `Off, ${plural(jobs, "job")} named` : "Off";
  return `On for ${plural(nodes, "node")}, ${plural(jobs, "job")} named`;
}

// What a change did: "Turned on for build-1; named example-app / scan".
export function lightChangeText(change: LightChange): string {
  const said = [
    change.on.length && `turned on for ${change.on.join(", ")}`, change.off.length && `turned off for ${change.off.join(", ")}`,
    change.added.length && `named ${change.added.map(place).join(", ")}`,
    change.removed.length && `no longer names ${change.removed.map(place).join(", ")}`,
  ].filter(Boolean).join("; ");
  return said ? said[0].toUpperCase() + said.slice(1) : "Changed nothing";
}
