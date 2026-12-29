// The relay's switch on a dev machine's own page (M36.2; src/features/away/RelaySwitch.tsx), for
// `npm run dev` in an `away` scene: on for 5 hours; off with `away-relay-off`; a VPS nobody named with
// `away-unreachable`; the node silent with the relay on with `away-no-node`; at home with `away-home`.
// Starting it lets the node answer again 5 s later. At home any six digits are a right code but 000000.

import { shownScreen, showScreen } from "./screens.ts";

type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any
const now = () => Math.round(Date.now() / 1000);
const HOME = process.env.MULEBOX_MOCK_SCENE === "away-home";
let relay: Body | null = null, lock: Body = { on: true, always: false, until: now() + 5 * 3600, connected: true, can_always: true };

export function relayBody(): Body {
  const which = shownScreen(), vps = which !== "away-unreachable";
  relay ??= which === "away-relay-off" ? { state: "off", until: null, nodes: null } : { state: "on", until: now() + 5 * 3600, nodes: false };
  return { node: "build-1", vps, home: HOME, relay: vps ? relay : { state: "unknown", until: null, nodes: null }, lock: HOME ? lock : null };
}

export function relayAct(said: Body): Body | null {
  if (said.code === "000000") return { error: "remote.code_wrong", message: "that code is wrong; 4 more wrong and codes are locked for 15 minutes" };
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
