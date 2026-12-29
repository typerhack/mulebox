// The node's relays as its pages show them (M36.4; option B of docs/design-system/m36/relay-on.html): a row
// each. A gateway that knows one gives none, and its one relay is read from the body itself, with no id. What
// the words of one relay read is a body too (`bodyOf`), so they are the same with one relay and with several.

import { byRelay, hostOf, sortDevices, type Device, type RemoteBody, type Service } from "./remote";

export const SEVERAL = "relays-v1";  // a gateway that takes another relay beside the first
export const canAdd = (body: RemoteBody) => Boolean(body.features?.includes(SEVERAL));
export const MOST_RELAYS = 8;

export interface RelayUser { name: string; role: "device" | "node"; backup?: boolean }
export interface Relay {
  id: string; name: string; named?: boolean; host?: string | null;
  url?: string | null;     // sent back with a code for it, so that no other relay is opened under its name
  broken?: string | null;  // why the node cannot read its files, or write its lock: it is shut then
  away: NonNullable<RemoteBody["away"]>;
  users: RelayUser[];
  service?: Service | null;
  // The decoy on its VPS; null: its gateway was told none, absent: an older gateway. `lost`: it had one; `total`: seen or not.
  decoy?: { listed?: boolean | null; refused?: boolean; lost?: boolean; total?: number; last?: number | null } | null;
}
// A relay whose decoy was used and not seen yet: whoever did it had the VPS's own files.
export interface DecoyUsed { relay: string; name: string; host?: string | null; count: number; through: number; generation?: string | null; first: number; last: number; from?: string | null }
// A relay that is no longer watched: its hash went without a word, or the relay would not take it.
export interface DecoyOff { relay: string; name: string; host?: string | null; why: "lost" | "refused" }
// `id`: null with a gateway that knows one relay; nothing is then named in what is sent.
export interface RelayRow extends Omit<Relay, "id"> { id: string | null }

export function relaysOf(body: RemoteBody): RelayRow[] {
  if (body.relays) return body.relays;
  const host = hostOf(body.relay);
  if (!host) return [];
  const users = (list: Device[] | undefined, role: RelayUser["role"]) => sortDevices(list ?? []).trusted.map((one) => ({ name: one.name, role }));
  return [{ id: null, name: host, host, away: body.away ?? { on: false }, users: [...users(body.nodes, "node"), ...users(body.devices, "device")], service: body.service }];
}
export const several = (body: RemoteBody) => relaysOf(body).length > 1;

// The body as it would be with this relay alone.
export function bodyOf(body: RemoteBody, relay: RelayRow): RemoteBody {
  if (relay.id === null) return body;
  const nodes = relay.users.some((one) => one.role === "node");
  return { ...body, relay: relay.host ? `wss://${relay.host}` : null, away: relay.away, service: { ...body.service, ...relay.service },
           far: body.far && { ...body.far, on: body.far.on && nodes } };
}

// All of them as one, for the picture of the route: let in when any is, and connected when any that is on is.
export function wholeOf(body: RemoteBody): RemoteBody {
  if (!several(body)) return body;
  const each = relaysOf(body).map((relay) => bodyOf(body, relay)).filter(byRelay);
  const open = each.flatMap((one) => (one.away?.on ? [one.away] : [])), up = each.filter((one) => one.service?.connected);
  const always = open.some((one) => one.always), ends = open.map((one) => one.until ?? 0);
  const lost = each.find((one) => one.service?.last_error)?.service;
  return { ...body,
    away: { on: open.length > 0, always, until: always || !open.length || ends.includes(0) ? null : Math.max(...ends) },
    service: body.service && { ...body.service, connected: up.length > 0, connected_since: up.length ? Math.min(...up.map((one) => one.service!.connected_since ?? Infinity)) : null,
      last_error: up.length ? null : lost?.last_error ?? null, last_error_kind: up.length ? null : lost?.last_error_kind ?? null } };
}

// "Uses it as its own" first; then the machines whose backup it is.
export const ownUsers = (relay: RelayRow) => relay.users.filter((one) => !one.backup);
export const backupUsers = (relay: RelayRow) => relay.users.filter((one) => one.backup);

// The relay and the backup a machine uses, after one of the two was picked: picking its backup as its own
// turns them round, and nothing is ever both.
export function picked(uses: string[], which: "own" | "backup", id: string): string[] {
  const [own, backup] = uses;
  if (which === "backup") return own ? (id && id !== own ? [own, id] : [own]) : id ? [id] : [];
  const next = id === backup ? own : backup;
  return next && next !== id ? [id, next] : [id];
}

// The relays a machine was given and has not heard of: it asks at its next request away, or at home.
export const unheard = (device: Device, relays: Relay[]) => (device.relays_heard === undefined ? []
  : relays.filter((one) => device.relays?.includes(one.id) && !device.relays_heard!.includes(one.id)));
