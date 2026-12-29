// The Remote access page's words (M27.10, page B of docs/design-system/remote-access-mockup.html,
// the owner's pick): what the gateway says (`GET /api/remote`, dashboard/remote_api.py) turned
// into the route's links, the away block and the devices' trust. Times are Unix seconds.

import { day, dayTime, duration, plural } from "./format";
import type { Relay } from "./relays";
import type { RemoteRoute } from "./route";

export type DeviceState = "trusted" | "revoked" | "expired";
export interface Device {
  name: string; short?: string | null; fingerprint?: string | null; projects?: string[] | null; compose?: string[] | null;
  paired_at?: number | null; last_used?: number | null; trust_ends?: number | null; state: DeviceState;
  revoked_at?: number | null; revoked_why?: string | null;
  relays?: string[]; relays_heard?: string[];  // the ids it uses, its own first, and those it has a token for (lib/relays.ts)
}
// One of the owner's nodes in other places (M27.11): paired as a device is, with what it is on
// (dashboard/remote_nodes.py; left out until it was here once). A count's `quiet_s`: since the last byte.
export interface Count { bytes: number; total?: number | null; quiet_s: number }
export interface FarJob { job_id: string; project?: string | null; job?: string | null; started_at?: number | null; snapshot?: Count | null; log?: Count | null }
export interface FarNode extends Device { online?: boolean; last_seen?: number | null; slots?: number; jobs?: FarJob[] }
export interface Limits { sessions: number; uploads: number; upload_bytes: number; watches: number; queued_jobs: number }
export interface Service {
  running?: boolean; version?: string | null; at?: number | null; connected?: boolean;
  connected_since?: number | null; last_error?: string | null; last_error_kind?: string | null;
  relay_until?: number | null; relay_says?: string | null; sessions?: { device: string; since?: number | null }[] | null;
  held?: { device: string; uploads: number; watches: number }[] | null;
}
export interface KnownProject { name: string; last_run?: number | null; away?: Record<string, number> }  // `away`: when each device last sent a job of it from away
export interface RemoteBody {
  installed: boolean;
  error?: string | null;
  protected?: boolean;
  two_factor?: "none" | "waiting" | "set";
  devices?: Device[];
  nodes?: FarNode[];
  far?: { on: boolean; since?: number | null; set_by?: string | null } | null;  // nodes in other places let in; null with a gateway before 1.163
  away?: { on: boolean; until?: number | null; always?: boolean; since?: number | null; set_by?: string | null };
  features?: string[];  // what the gateway can, such as "always-v1" (lib/relayRow.ts)
  relay?: string | null;
  relays?: Relay[];     // each of them, from a gateway that knows several (M36.4)
  sealed?: boolean;     // nobody on the network reads what this page sends, so a home token may be typed on it
  limits?: Limits | null;
  service?: Service | null;
  known?: KnownProject[];
  route: RemoteRoute | null;
}

export const STALE_S = 30;      // the service writes its status every 5 s (dashboard/remote_route.py)
export const SOON_DAYS = 14;    // a device's trust ending within this is said with a warning (M36.2)

// The relay's host from its address: "wss://m.example.com" is "m.example.com".
export const hostOf = (relay: string | null | undefined) =>
  (relay ? relay.replace(/^[a-z]+:\/\//i, "").replace(/\/.*$/, "").replace(/:443$/, "") : null);

// A moment as a row says it: the time alone today, else the day and time.
export const when = (at: number, now: number) => {
  const said = dayTime(at, now);
  return said.startsWith("today ") ? said.slice(6) : said;
};

// Whether home holds the relay at all: for dev machines away, or nodes in other places.
export const byRelay = (body: RemoteBody) => Boolean(body.away?.on || body.far?.on);

// "Away until 21:30", "Nodes in other places let in" or "LAN only", the panel's note.
export function noteOf(body: RemoteBody, now: number): string {
  const away = body.away;
  if (!away?.on) return body.far?.on ? "Nodes in other places let in" : "LAN only";
  if (away.always) return "Always connected";
  return away.until ? `Away until ${when(away.until, now)}` : "Away mode on";
}

export type LinkLook = "on" | "down" | "idle" | "trying";
export interface LinkWords { look: LinkLook; word: string; more: string }

// The devices connected now, each once, in the order their sessions began.
export function connected(body: RemoteBody): string[] {
  const names = (body.service?.sessions ?? []).map((s) => s.device).filter(Boolean);
  return [...new Set(names)];
}

const fresh = (service: Service | null | undefined, now: number) =>
  Boolean(service?.running) && typeof service?.at === "number" && now - service.at <= STALE_S;

// The link from the relay to the node: connected, unreachable, connecting, not dialled while
// both switches are off, or unknown when the gateway's report is stale.
export function relayLink(body: RemoteBody, now: number): LinkWords {
  const service = body.service;
  if (!byRelay(body)) return { look: "idle", word: "Not dialled", more: "home calls the relay only while a switch is on" };
  if (!fresh(service, now)) {
    const at = service?.at;
    return { look: "idle", word: "Status unknown",
             more: typeof at === "number" ? `the gateway last reported at ${when(at, now)}` : "the gateway's service has not reported" };
  }
  if (service?.connected) {
    return { look: "on", word: "Connected", more: service.connected_since ? `since ${when(service.connected_since, now)}` : "now" };
  }
  if (service?.last_error) return { look: "down", word: "Unreachable", more: service.last_error };
  return { look: "trying", word: "Connecting", more: "the gateway is dialling the relay" };
}

// Away mode's time: until when, and what is left of it.
export function awayWords(body: RemoteBody, now: number): { title: string; left: string | null } {
  const away = body.away;
  if (!away?.on) return { title: "Away mode is off", left: null };
  if (away.always) return { title: "Always connected", left: null };
  if (!away.until) return { title: "Away mode is on", left: null };
  return { title: `Away mode is on until ${when(away.until, now)}`, left: away.until > now ? `${duration(away.until - now)} left` : "ending now" };
}

// A device's trust in words: "Trusted until 18 Feb, or 30 days unused", or a warning two weeks before.
export function trustWords(device: Device, now: number): { soon: boolean; text: string } {
  if (device.state === "revoked") {
    const at = device.revoked_at ? `Revoked ${day(device.revoked_at, now)}` : "Revoked";
    return { soon: false, text: device.revoked_why ? `${at}: ${device.revoked_why}` : at };
  }
  if (device.state === "expired") {
    return { soon: false, text: `Trust ended${device.trust_ends ? ` ${day(device.trust_ends, now)}` : ""}. Pair it again at home.` };
  }
  const ends = device.trust_ends;
  if (!ends) return { soon: false, text: "Trusted while used at least every 30 days" };
  const days = Math.max(0, Math.ceil((ends - now) / 86400));
  if (days <= SOON_DAYS) {
    return { soon: true, text: `Trust ends ${days === 0 ? "today" : `in ${plural(days, "day")}`}, on ${day(ends, now)}. Pair it again at home before then.` };
  }
  return { soon: false, text: `Trusted until ${day(ends, now)}, or 30 days unused` };
}

// Trusted devices first, by last use; then the revoked and expired, newest first.
export function sortDevices<D extends Device>(devices: D[]): { trusted: D[]; gone: D[] } {
  const used = (d: Device) => d.last_used ?? d.paired_at ?? 0;
  return {
    trusted: devices.filter((d) => d.state === "trusted").sort((a, b) => used(b) - used(a)),
    gone: devices.filter((d) => d.state !== "trusted").sort((a, b) => (b.revoked_at ?? b.trust_ends ?? 0) - (a.revoked_at ?? a.trust_ends ?? 0)),
  };
}

// Pairings refused now, one entry a device name, the latest let go first (DeviceHistory).
export interface Former { name: string; trusted: boolean; rows: Device[] }
export function formerDevices(devices: Device[]): Former[] {
  const { trusted, gone } = sortDevices(devices), names = [...new Set(gone.map((d) => d.name))];
  return names.map((name) => ({ name, trusted: trusted.some((d) => d.name === name), rows: gone.filter((d) => d.name === name) }));
}

// The settings history's rows for remote access: away mode on until a time, or off; nodes in
// other places let in, or not.
export interface RemoteChange { id: string; on: boolean; title: string; by: string | null; at: string }
export function remoteChanges(changes: { id: string; setting: string; new: string | null; by: string | null; at: number }[],
                              now: number): RemoteChange[] {
  return changes.filter((c) => c.setting === "away" || c.setting === "far_nodes").sort((a, b) => b.at - a.at).map((c) => {
    if (c.setting === "far_nodes") return { id: c.id, on: c.new !== "off", by: c.by, at: dayTime(c.at, now), title: `Nodes in other places ${c.new === "off" ? "not let in" : "let in"}` };
    if (c.new === "always") return { id: c.id, on: true, by: c.by, at: dayTime(c.at, now), title: "Always connected" };
    const until = Number(c.new), on = c.new !== "off" && c.new !== null && Number.isFinite(until) && until > 0;
    return { id: c.id, on, by: c.by, at: dayTime(c.at, now),
             title: on ? `Away mode on until ${dayTime(until, now)}` : "Away mode off" };
  });
}
