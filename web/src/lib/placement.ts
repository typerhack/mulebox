// Where jobs go (M27.11; dashboard/placement_api.py): one order of nodes per system and what
// agents may pick, with the words the page says about them. A step's wait is how long a job is
// left to the nodes above it; the first one's counts for nothing.

import { plural } from "./format";

export interface Step { node: string; far: boolean; wait_s: number; online: boolean; projects?: string[] }
export interface SystemOrder { chosen: boolean; steps: Step[] }
export type AgentLevel = "allow" | "ask" | "never";
export interface AgentPicks { level: AgentLevel; never: string[] }
export interface Week { jobs: number; on: Record<string, number> }
export interface PlacementBody { systems: Record<string, SystemOrder>; agents: AgentPicks; week: Record<string, Week> }

// The part of the Settings window's Nodes that is this page; no node's name can hold a "*".
export const WHERE_PART = "*where";
export const WHERE_NAME = "Where jobs go";

export const SYSTEM_NAMES: Record<string, string> = { linux: "Linux", macos: "macOS" };
export const systemName = (system: string) => SYSTEM_NAMES[system] ?? system;

export const LEVELS: { value: AgentLevel; label: string }[] = [
  { value: "allow", label: "Allow, with a reason" }, { value: "ask", label: "Ask me first" }, { value: "never", label: "Never" },
];
export const LEVEL_SAYS: Record<AgentLevel, string> = {
  allow: "The agent's reason is kept on the job. A pick never runs a project where you did not allow it, and never moves a job ahead in the line.",
  ask: "The job goes by the order until you answer the agent's pick.",
  never: "Every job an agent sends goes by the order.",
};

export function isPlacement(body: unknown): body is PlacementBody {
  const found = body as PlacementBody | null;
  return Boolean(found && typeof found.systems === "object" && found.systems && typeof found.agents?.level === "string"
    && Array.isArray(found.agents.never) && typeof found.week === "object" && found.week
    && Object.values(found.systems).every((order) => Array.isArray(order?.steps)));
}

// The waits offered; one set to another figure (`mulebox nodes order`) is offered beside them.
export const WAITS = [0, 30, 60, 120, 300, 600, 1800, 3600];
export const waitsFor = (now: number) => [...new Set([...WAITS, now])].sort((a, b) => a - b);
export function waitText(seconds: number): string {
  if (seconds === 0) return "no wait";
  if (seconds % 3600 === 0) return `${seconds / 3600} h`;
  if (seconds % 60 === 0) return `${seconds / 60} min`;
  return seconds > 60 ? `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s` : `${seconds} s`;
}

// What stands before the wait of the step at `at`: who had the job until then.
export function beforeWait(steps: Step[], at: number): string {
  const above = steps.slice(0, at);
  const who = steps[at].far && above.every((step) => !step.far) ? "home" : above.length === 1 ? above[0].node : "none above";
  return `If ${who} ${who === "none above" ? "can" : "cannot"} start it within`;
}
// A job leaves home at the first node in another place that has one at home above it.
export const leavesHome = (steps: Step[], at: number) =>
  steps[at].far && at > 0 && steps.slice(0, at).every((step) => !step.far);

export type Plain = [string, number][];
export const plain = (steps: Step[]): Plain => steps.map((step) => [step.node, step.wait_s]);
// The first one's wait counts for nothing, so a difference there is none.
export const sameOrder = (a: Step[], b: Step[]) =>
  a.length === b.length && a.every((step, i) => step.node === b[i].node && (i === 0 || step.wait_s === b[i].wait_s));
export const sameBase = (a: Plain, b: Plain) => JSON.stringify(a) === JSON.stringify(b);
export const samePicks = (a: AgentPicks, b: AgentPicks) =>
  a.level === b.level && [...a.never].sort().join(" ") === [...b.never].sort().join(" ");

// The page's line in the window's list.
export function whereWords(body: PlacementBody | null): string {
  if (!body) return "Reading";
  const count = Object.keys(body.systems).length;
  return Object.values(body.systems).some((order) => order.chosen) ? `${plural(count, "system")}, set by you` : `${plural(count, "system")}, as installed`;
}

// The nodes in other places a change of order may send more jobs to: those at another step, or
// with a shorter wait. Said beside the code; which change needs one is the coordinator's word.
export function farInDoubt(old: Step[], next: Step[]): Step[] {
  return next.filter((step, at) => {
    if (!step.far) return false;
    const was = old.findIndex((one) => one.node === step.node);
    return was < 0 || at < was || step.wait_s < old[was].wait_s || next.slice(at + 1).some((one) => {
      const before = old.find((o) => o.node === one.node);
      return !one.far && before !== undefined && one.wait_s > before.wait_s;
    });
  });
}

// "61 jobs in the last 7 days, 2 of them on office-1".
export function weekText(week: Week | undefined, node: string): string {
  if (!week?.jobs) return "no job in the last 7 days";
  const there = week.on[node] ?? 0;
  return `${plural(week.jobs, "job")} in the last 7 days, ${there ? `${there} of them` : "none"} on ${node}`;
}
