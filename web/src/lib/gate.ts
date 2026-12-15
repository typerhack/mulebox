// Smart or standard CI, in the words of the GitHub CI window (M34.7, option A of
// docs/design-system/m34/smart-ci.html; the server: dashboard/gate_api.py). A project is Smart or
// Standard and always says where that comes from; never "on" and "off". Standard is plain ink:
// it checks more, never less.

import { ago, plural } from "./format";

export type Mode = "smart" | "standard";
export interface Maker { agent?: string; person?: string; machine?: string; session?: string }
export interface Own { mode: Mode; by?: Maker | null; origin?: string | null; at: number }
export interface GateProject {
  project: string;
  mode: Mode;
  from: "project" | "node default" | "default";
  own: Own | null;
  last_asked: number | null;
  asked_week?: number;
  skipped_week?: number;
}
export interface GateChange { project: string | null; mode: Mode | null; by?: Maker | null; origin?: string | null; at: number }
export interface GateBody {
  default: { mode: Mode; from: string; by?: Maker | null; at?: number };
  projects: GateProject[];
  changes: GateChange[];
  now: number;
}

export const MODE_WORD: Record<Mode, string> = { smart: "Smart", standard: "Standard" };
const ASKS_WITHIN_S = 30 * 86400;  // a CI that asked within this still asks

// Who made a switch, in words: the agent, the dashboard, or the terminal on a machine.
export function makerText(by: Maker | null | undefined): string {
  if (!by) return "someone";
  if (by.person) return by.person;
  if (by.agent) return by.machine ? `${by.agent} on ${by.machine}` : by.agent;
  return by.machine ? `the terminal on ${by.machine}` : "the terminal";
}
export const makerKind = (by: Maker | null | undefined): "agent" | "dashboard" | "terminal" =>
  by?.agent ? "agent" : by?.person === "the dashboard" ? "dashboard" : "terminal";

export const whereText = (p: GateProject) => (p.from === "project" ? "the project's own" : "from the node default");

// What its workflow does: asks the node, with the week's figure, or not yet. Standard records no
// question (coordinator/passed.py), so a standard project's workflow is only known from before.
export function flowText(p: GateProject, now: number): { asks: boolean; head: string; rest: string } {
  const asks = p.last_asked !== null && now - p.last_asked < ASKS_WITHIN_S;
  if (p.mode === "standard") {
    return { asks: true, head: "Every CI job runs; nothing is recorded.",
             rest: p.last_asked !== null ? "Its workflow has asked the node, so Smart works the moment it is chosen."
               : "Whether its workflow asks is not known: standard records no question." };
  }
  if (!asks) {
    return { asks, head: "Its CI does not ask yet, so smart does nothing here.",
             rest: "In the project, `mulebox gate status` shows the step its workflow needs." };
  }
  const asked = p.asked_week ?? 0, skipped = p.skipped_week ?? 0;
  return { asks, head: "Its CI asks the node.",
           rest: asked ? `This week ${skipped} of ${plural(asked, "CI job")} it asked about had passed and were skipped.`
             : `Last asked ${ago(p.last_asked, now)}.` };
}

// One switch, as the list under the window says it.
export function changeText(change: GateChange, before: GateChange | undefined): string {
  const to = change.mode ? MODE_WORD[change.mode] : "the node default";
  const from = before ? (before.mode ? MODE_WORD[before.mode] : "the node default") : null;
  return from ? `${from} to ${to}` : `set to ${to}`;
}

// How many projects follow the node default.
export const following = (projects: GateProject[]) => projects.filter((p) => p.from !== "project").length;
