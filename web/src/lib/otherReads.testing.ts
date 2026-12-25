// For tests: what the Settings window reads besides what a test is about, answered with plain
// defaults, so a test of one category can serve only its own requests. Gives null for any other
// URL. Used by the tests of each category the window holds.

import type { TwoFactorBody } from "./twoFactor";
import type { AsksBody } from "./asks";
import type { BarIconBody } from "./barIcon";
import type { GateBody } from "./gate";
import type { LightBody } from "./light";
import type { MirrorsBody } from "./mirrors";
import type { PasswordBody } from "./password";
import type { PlacementBody } from "./placement";
import type { Rules, RulesBody } from "./types";

export const RULES: Rules = { projects: {}, branches: {}, workflows: {}, github: 0, aging_min: 30, shortest_first: false, fair_turns: false };
export const RULES_BODY: RulesBody = { rules: RULES, defaults: RULES, levels: { min: -1, max: 1, words: { low: -1, normal: 0, high: 1 } }, projects: [] };
export const GATE_BODY: GateBody = { default: { mode: "smart", from: "default" }, projects: [], changes: [], now: 1_000_000 };
export const LIGHT_BODY: LightBody = { nodes: [], off: [], jobs: [], changes: [], version: "v1", need: 5, cores: 1, days: 14, now: 1_000_000 };
export const MIRRORS_BODY: MirrorsBody = { node: ["docker.io"], node_set: false, projects: {}, known: [], changes: [], now: 1_000_000 };
export const PLACEMENT_BODY: PlacementBody = { agents: { level: "allow", never: [] }, week: {}, systems: { linux: { chosen: false, steps: [
  { node: "build-1", far: false, wait_s: 30, online: true }, { node: "build-2", far: false, wait_s: 30, online: true }] } } };
export const ASKS_BODY: AsksBody = { asks: [], changes: [], agents: "ask", editable: true };

export const PASSWORD_BODY: PasswordBody = { lan: true, set: false, code: true, url: "http://192.168.1.50:8090", range: "192.168.1.0/24", tls: false,
  signed_in: 0, others: 0, here: false, min: 10, max: 1024, editable: true };

export const BAR_ICON_BODY: BarIconBody = { here: "build-1", machines: [], show_count: false, editable: true, now: 1_000_000 };

export const TWO_FACTOR_BODY: TwoFactorBody = { state: "on", since: 1_796_558_400, editable: true, plain: true };

const json = (body: unknown) => Promise.resolve(new Response(JSON.stringify(body)));

export function otherReads(url: string): Promise<Response> | null {
  if (url === "/api/session") return json({ action_token: "token" });
  if (url === "/api/queue/rules") return json(RULES_BODY);
  if (url === "/api/gate") return json(GATE_BODY);
  if (url === "/api/light") return json(LIGHT_BODY);
  if (url === "/api/mirrors") return json(MIRRORS_BODY);
  if (url === "/api/placement") return json(PLACEMENT_BODY);
  if (url === "/api/password") return json(PASSWORD_BODY);
  if (url === "/api/bar-icon") return json(BAR_ICON_BODY);
  if (url === "/api/two-factor") return json(TWO_FACTOR_BODY);
  if (url.startsWith("/api/asks")) return json(ASKS_BODY);
  return null;
}
