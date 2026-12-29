// The relay's switch on a dev machine's own page (M36.2; src/features/away/RelaySwitch.tsx), for
// `npm run dev` in an `away` scene: on for 5 hours; off with `away-relay-off`; a VPS nobody named with
// `away-unreachable`; the node silent with the relay on with `away-no-node`; at home with `away-home`.
// `away-several` and `away-home-several` have three relays, one with no VPS named here.
// Starting it lets the node answer again 5 s later. At home any six digits are a right code but 000000.

import { shownScreen, showScreen } from "./screens.ts";

type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any
const now = () => Math.round(Date.now() / 1000);
const SCENE = process.env.MULEBOX_MOCK_SCENE ?? "", HOME = SCENE.startsWith("away-home");
let relay: Body | null = null, lock: Body = { on: true, always: false, until: now() + 5 * 3600, connected: true, can_always: true };

const studio: Body = { state: "on", until: null, nodes: false };
let each: Body[] = [
  { id: "first", name: "main", vps: true, use: "own", relay: { state: "on", until: now() + 5 * 3600, nodes: false }, lock: HOME ? lock : null },
  { id: "3f1c9a5b7d2e4860", name: "studio", vps: true, use: "backup", relay: studio, lock: HOME ? { ...lock, always: true, until: null } : null },
  { id: "b82d0c6e19f4a735", name: "relay.example.org", vps: false, use: null, relay: { state: "unknown", until: null, nodes: null }, lock: HOME ? { ...lock, on: false, until: null, connected: false } : null },
];

if (HOME) each.forEach((one, at) => { const host = ["m.example.com", "relay.example.net", "relay.example.org"][at]; Object.assign(one, { host, url: `wss://${host}` }); });

export function relayBody(): Body {
  if (SCENE.endsWith("several")) {
    if (shownScreen() === "away-relay-off") each = each.map((one) => (one.vps ? { ...one, relay: { state: "off", until: null, nodes: null } } : one));
    const used = each.filter((one) => one.use), states = used.map((one) => one.relay.state);
    return { node: "build-1", vps: true, home: HOME, lock: each[0].lock, relays: each, relay: { ...each[0].relay, state: states.includes("on") ? "on" : "off" } };
  }
  const which = shownScreen(), vps = which !== "away-unreachable";
  relay ??= which === "away-relay-off" ? { state: "off", until: null, nodes: null } : { state: "on", until: now() + 5 * 3600, nodes: false };
  return { node: "build-1", vps, home: HOME, relay: vps ? relay : { state: "unknown", until: null, nodes: null }, lock: HOME ? lock : null };
}

export function relayAct(said: Body): Body | null {
  if (said.code === "000000") return { error: "remote.code_wrong", message: "that code is wrong; 4 more wrong and codes are locked for 15 minutes" };
  if (said.relay) {
    const until = said.always ? null : now() + said.seconds, on = said.act === "on";
    each = each.map((one) => (one.id === said.relay ? { ...one, relay: { state: on ? "on" : "off", until: on ? until : null, nodes: on ? false : null } } : one));
    if (on && !HOME) setTimeout(() => showScreen(""), 5000);
    return null;
  }
  if (said.act === "on") {
    const until = said.always ? null : now() + said.seconds;
    relay = { state: "on", until, nodes: false };
    if (said.code) lock = { ...lock, on: true, always: Boolean(said.always), until };
    setTimeout(() => showScreen(""), 5000);
  } else {
    relay = { state: "off", until: null, nodes: null };
    if (said.lock) lock = { ...lock, on: false, always: false, until: null };
    if (!HOME) showScreen("away-relay-off");
  }
  return null;
}
