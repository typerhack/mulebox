// The scenes of a page a dev machine opens away from home (M27.22, M36; mulebox/dashboard/away/), for
// `npm run dev`: `away` with every change open, `away-locked` after too many wrong codes, `away-old`
// with a gateway that does not answer remote access from away yet. The page is told by `data-away`, as the
// real server writes it. `away-several`: with a relay and a backup (M36.4). Any six digits are a right code but 000000. Every name is an example.

import type { Plugin } from "vite";

import { remoteAudit } from "./remoteAudit.ts";

const WHICH = process.env.MULEBOX_MOCK_SCENE ?? "";
export const isAway = WHICH.startsWith("away");
const now = () => Date.now() / 1000;
const DAY = 86400;
type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any

const device: Body = {
  name: "alice-laptop", short: "7f3a91c2", fingerprint: `SHA256:7f3a91c2${"7f3a91c2e0b455d8".repeat(2)}`, state: "trusted",
  projects: ["docs-site", "example-api", "example-app"], compose: ["example-api"], paired_at: now() - 30 * DAY, last_used: now() - 4, trust_ends: now() + 60 * DAY,
  revoked_at: null, revoked_why: null };
let others = [{ name: "alice-desktop", last_used: now() - 3 * 3600 }, { name: "alice-mini", last_used: now() - 9 * DAY }];

export function awayRemote(): Body {
  if (WHICH === "away-old") {
    return { error: "remote.gateway_old", message: "the gateway on the node is too old to show or change remote access from away: `mulebox remote upgrade` brings it up to date from here, or `mulebox setup` at home" };
  }
  return {
    features: ["remote-page-v1"], now: now(), device, away: { on: true, until: now() + 5 * 3600 }, others, uploads: 1, watches: 1,
    relays: WHICH === "away-several" ? [
      { id: "first", name: "main", url: "wss://m.example.com", connected_since: now() - 3 * 3600, on: true, until: now() + 5 * 3600, always: false, in_use: true },
      { id: "3f1c9a5b7d2e4860", name: "studio", url: "wss://relay.example.net", connected_since: now() - DAY, on: true, until: null, always: true, in_use: false },
    ] : [{ url: "wss://m.example.com", connected_since: now() - 3 * 3600 }], sessions: [{ since: now() - 600 }, { since: now() - 20 }],
    limits: { sessions: 8, uploads: 2, upload_bytes: 2 * 1024 ** 3, watches: 8, queued_jobs: 20 },
    codes_locked_until: WHICH === "away-locked" ? now() + 1700 : null,
    may: ["compose_on", "project_add", ...(others.length ? ["revoke"] : []), "compose_off", "project_off", "revoke_self", "lock"],
    audit: remoteAudit(null, true).entries.filter((entry) => entry.device === "alice-laptop"),
  };
}

export function awayChange(said: Body): Body {
  const coded = ["compose_on", "project_add", "revoke"].includes(said.change);
  if (coded && WHICH === "away-locked") return { error: "remote.code_locked", message: "codes from this device are locked: none is taken for 1700 s" };
  if (coded && !said.code) return { error: "remote.code_needed", message: "this needs a code from the owner's authenticator app" };
  if (coded && said.code === "000000") return { error: "remote.code_wrong", message: "that code is wrong; 4 more wrong and codes are locked for 15 minutes" };
  const add = (key: string) => { device[key] = [...new Set([...device[key], said.project])].sort(); };
  const drop = (key: string) => { device[key] = device[key].filter((name: string) => name !== said.project); };
  if (said.change === "compose_on") add("compose");
  if (said.change === "project_add") add("projects");
  if (said.change === "compose_off" || said.change === "project_off") drop("compose");
  if (said.change === "project_off") drop("projects");
  if (said.change === "revoke") others = others.filter((one) => one.name !== said.device);
  return { change: said.change, changed: true, ends: said.change === "lock" || said.change === "revoke_self" };
}

export const awayOnPage = (): Plugin => ({
  name: "away-page", apply: "serve",
  transformIndexHtml: (html) => (isAway ? html.replace("<html ", `<html data-away='{"node": "build-1", "device": "alice-laptop"}' `) : html),
});
