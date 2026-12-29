// Remote access as a dev machine away from home reads it (M36, design.md, The Remote access page, from
// away; `GET /api/remote` of the page's own server there, mulebox/dashboard/away/remote.py): its own
// row, and in `may` the changes open to it now. The page draws a control only for what `may` names.

import { duration, plural } from "./format";
import { hostOf, when, type Device, type Limits } from "./remote";
import type { AuditEntry } from "./remoteAudit";

export type AwayChange = "compose_on" | "project_add" | "revoke" | "compose_off" | "project_off" | "revoke_self" | "lock";
export interface AwayRemote {
  now: number;
  device: Device;
  away: { on: boolean; until?: number | null; always?: boolean };
  // With a gateway that knows several, each this machine uses, its own first (M36.4): named, and with its lock.
  relays: { url: string; connected_since?: number | null; id?: string; name?: string; on?: boolean; until?: number | null; always?: boolean; in_use?: boolean }[];
  limits: Limits;
  sessions: { since: number }[];
  uploads: number;
  watches: number;
  codes_locked_until?: number | null;
  others: { name: string; last_used?: number | null }[];
  may: AwayChange[];
  audit: AuditEntry[];
}

export const LEFT_AT_HOME = "Only at home: pairing and 2FA codes, higher limits, opening the lock or a longer time, "
  + "nodes in other places, another machine's projects, and the node's settings.";

// How this page's own way home stands: the lock, the relay, and what this machine holds open now.
export function wayWords(body: AwayRemote, node: string): string[] {
  const used = body.relays.length > 1 ? body.relays : null, now = body.now;
  const relay = body.relays[0], until = body.away.until;
  const open = [plural(body.sessions.length, "session"), ...(body.uploads ? [plural(body.uploads, "upload")] : []),
                ...(body.watches ? [`${plural(body.watches, "log")} followed`] : [])];
  if (used) {
    const by = used.find((one) => one.in_use), rest = used.filter((one) => one !== by);
    return [
      ...(by ? [`This machine comes by ${by.name}${by === used[0] ? "" : ", its backup"}: the lock is open there ${by.always || !by.until ? "until it is turned off" : `until ${when(by.until, now)}`}.`] : []),
      ...rest.map((one) => `${one === used[0] ? "Its own relay" : "Its backup"} ${one.name}: ${!one.on ? "the lock is shut there" : one.connected_since ? `${node} is connected since ${when(one.connected_since, now)}` : `${node} is not connected to it`}.`),
      `Open from this dev machine now: ${open.join(", ")}.`,
    ];
  }
  return [
    body.away.always ? "The lock is always open: this dev machine can reach the node at any time." : until ? `The lock is open until ${when(until, body.now)}, ${duration(Math.max(0, until - body.now))} left.` : "The lock is open.",
    ...(relay ? [`${node} is connected to the relay ${hostOf(relay.url)}${relay.connected_since ? ` since ${when(relay.connected_since, body.now)}` : ""}.`] : []),
    `Open from this dev machine now: ${open.join(", ")}.`,
  ];
}

// While wrong codes have locked this device out: until when, and what still works.
export function lockedWords(body: AwayRemote, now: number): string | null {
  const until = body.codes_locked_until;
  if (!until || until <= now) return null;
  return `Too many wrong codes came from this dev machine, so none is taken from it until ${when(until, now)}. What needs no code still works, and so do codes at home.`;
}
