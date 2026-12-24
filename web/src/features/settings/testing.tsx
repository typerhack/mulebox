// What the Settings window's own tests share: two nodes on the live stream, a stand-in server
// for every read the window makes, which keeps each change sent, and the page's ways in: the
// gear, the Jobs box's two buttons and a node's settings button, beside the one window.

import { render } from "@testing-library/react";
import { vi } from "vitest";

import { reply } from "../../lib/heldServer.testing";
import type { NodeSettings } from "../../lib/nodeSettings";
import type { AgentsOption } from "../../lib/asks";
import type { LightBody } from "../../lib/light";
import type { MirrorsBody } from "../../lib/mirrors";
import { ASKS_BODY, GATE_BODY, LIGHT_BODY, MIRRORS_BODY, PLACEMENT_BODY, RULES, RULES_BODY } from "../../lib/otherReads.testing";
import type { PlacementBody } from "../../lib/placement";
import type { Machine, Rules } from "../../lib/types";
import { machinesStore } from "../../state/live";
import { TipProvider } from "../../ui/Tip";
import { GateButton } from "../gate/GateButton";
import { NodeSettingsButton } from "../machines/NodeSettingsButton";
import { OrderButton } from "../order/OrderButton";
import { SettingsButton } from "./SettingsButton";
import { SettingsHost } from "./SettingsWindow";

export const node = (name: string, more: Partial<Machine> = {}): Machine =>
  ({ name, state: "available", slots: 2, free_slots: 2, capabilities: [], jobs: [], cores: 8, version: "1.132.3",
     settings_pending: false, ...more });

export const nodeView = (name: string, more: Partial<NodeSettings> = {}): NodeSettings => ({
  worker: name, online: true, version: "1.132.3", running: 0, applies: true, pending: null, error: null, editable: true,
  current: { slots: 2, dev: false, keep_free: "10%", unused_days: 7, keep_latest: true, idle_days: 14, min_free: "5GB" },
  suggested: { slots: 2, reason: "8 cores" }, choices: { slots: { min: 1, max: 64 } }, ...more,
});

export interface Sent { url: string; body: unknown }

// What the stand-in server holds, changed by a test as another viewer would: each node's
// settings, the Agents option, the order rules, Docker mirrors and where jobs go.
export interface Live { views: Record<string, Partial<NodeSettings>>; agents: AgentsOption; rules: Rules; light: LightBody; mirrors: MirrorsBody; placement: PlacementBody }

// Answers every read; a POST is kept and answered with what is stored, or refused when `refuse`
// names its URL. A URL in `hold` has its next POST held, answered only by `release()`.
export function serve(refuse: Record<string, [number, string]> = {}, hold: string[] = []) {
  const sent: Sent[] = [];
  const live: Live = { views: {}, agents: "ask", rules: RULES, light: LIGHT_BODY, mirrors: MIRRORS_BODY, placement: PLACEMENT_BODY };
  const held: (() => void)[] = [];
  const answer = (url: string) => {
    if (url === "/api/queue/rules") return reply({ ...RULES_BODY, rules: live.rules });
    if (url === "/api/gate") return reply(GATE_BODY);
    if (url === "/api/light") return reply(live.light);
    if (url === "/api/mirrors") return reply(live.mirrors);
    if (url === "/api/placement") return reply(live.placement);
    if (url.startsWith("/api/asks")) return reply({ ...ASKS_BODY, agents: live.agents });
    const found = /^\/api\/machines\/([^/]+)\/settings$/.exec(url);
    if (found) { const name = decodeURIComponent(found[1]); return reply(nodeView(name, live.views[name])); }
    return reply("not here", 404);
  };
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (url === "/api/session") return reply({ action_token: "token" });
    if (init?.method === "POST") {
      sent.push({ url, body: JSON.parse(String(init.body)) });
      const at = hold.indexOf(url);
      if (at >= 0) {
        hold.splice(at, 1);
        return new Promise<Response>((done) => { held.push(() => void answer(url).then(done)); });
      }
      if (refuse[url]) return reply(refuse[url][1], refuse[url][0]);
    }
    return answer(url);
  }));
  const release = () => held.shift()?.();
  return Object.assign(sent, { live, release });
}

export function page(machines: Machine[] = [node("build-1", { host: true }), node("build-2")]) {
  machinesStore.set({ machines, total: machines.length, online: machines.length, free_slots: 4 });
  return render(
    <TipProvider>
      <SettingsButton /><OrderButton /><GateButton />
      {machines.map((m) => <NodeSettingsButton key={m.name} machine={m} />)}
      <SettingsHost />
    </TipProvider>,
  );
}
