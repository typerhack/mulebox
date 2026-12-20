// For tests: what the Settings window reads besides what a test is about, answered with plain
// defaults, so a test of one category can serve only its own requests. Gives null for any other
// URL. Used by the tests of each category the window holds.

import type { AsksBody } from "./asks";
import type { GateBody } from "./gate";
import type { MirrorsBody } from "./mirrors";
import type { Rules, RulesBody } from "./types";

export const RULES: Rules = { projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false };
export const RULES_BODY: RulesBody = { rules: RULES, defaults: RULES, levels: { min: -1, max: 1, words: { low: -1, normal: 0, high: 1 } }, projects: [] };
export const GATE_BODY: GateBody = { default: { mode: "smart", from: "default" }, projects: [], changes: [], now: 1_000_000 };
export const MIRRORS_BODY: MirrorsBody = { node: ["docker.io"], node_set: false, projects: {}, known: [], changes: [], now: 1_000_000 };
export const ASKS_BODY: AsksBody = { asks: [], changes: [], agents: "ask", editable: true };

const json = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body)));

export function otherReads(url: string): Promise<Response> | null {
  if (url === "/api/session") return json({ action_token: "token" });
  if (url === "/api/queue/rules") return json(RULES_BODY);
  if (url === "/api/gate") return json(GATE_BODY);
  if (url === "/api/mirrors") return json(MIRRORS_BODY);
  if (url.startsWith("/api/asks")) return json(ASKS_BODY);
  return null;
}
