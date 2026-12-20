// The Remote access page's words (M27.10, page B of docs/design-system/remote-access-mockup.html,
// the owner's pick): what the gateway says (`GET /api/remote`, dashboard/remote_api.py) turned
// into the route's links, the away block and the devices' trust. Times are Unix seconds.

import { clockTime, day, dayTime, duration, plural } from "./format";
import type { RemoteRoute } from "./route";

export type DeviceState = "trusted" | "revoked" | "expired";
export interface Device {
  name: string; short?: string | null; fingerprint?: string | null; projects?: string[] | null;
  paired_at?: number | null; last_used?: number | null; trust_ends?: number | null; state: DeviceState;
  revoked_at?: number | null; revoked_why?: string | null;
}
export interface Limits { sessions: number; uploads: number; upload_bytes: number; watches: number; queued_jobs: number }
export interface Service {
  running?: boolean; version?: string | null; at?: number | null; connected?: boolean;
  connected_since?: number | null; last_error?: string | null; sessions?: { device: string; since?: number | null }[] | null;
}
export interface RemoteBody {
  installed: boolean;
  error?: string | null;
  protected?: boolean;
  two_factor?: "none" | "waiting" | "set";
  devices?: Device[];
  away?: { on: boolean; until?: number | null; set_by?: string | null };
  relay?: string | null;
  limits?: Limits | null;
  service?: Service | null;
  route: RemoteRoute | null;
}

export const STALE_S = 30;      // the service writes its status every 5 s (dashboard/remote_route.py)
export const SOON_DAYS = 7;     // a device's trust ending within this is said with a warning

// The relay's host from its address: "wss://m.example.com" is "m.example.com".
export const hostOf = (relay: string | null | undefined) =>
  (relay ? relay.replace(/^[a-z]+:\/\//i, "").replace(/\/.*$/, "") : null);

// A moment as a row says it: the time alone today, else the day and time.
export const when = (at: number, now: number) => {
  const said = dayTime(at, now);
  return said.startsWith("today ") ? said.slice(6) : said;
};

// "Away until 21:30" or "LAN only", the panel's note.
export function noteOf(body: RemoteBody, now: number): string {
  const away = body.away;
  if (!away?.on) return "LAN only";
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
// away mode is off, or unknown when the gateway's report is stale.
export function relayLink(body: RemoteBody, now: number): LinkWords {
  const service = body.service;
  if (!body.away?.on) return { look: "idle", word: "Not dialled", more: "the gateway stays silent while away mode is off" };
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

// The link from the devices to the relay.
export function deviceLink(body: RemoteBody, now: number): LinkWords {
  const names = connected(body), relay = relayLink(body, now);
  if (!body.away?.on) return { look: "idle", word: "None connected", more: "away mode is off" };
  if (relay.look === "down") return { look: "idle", word: "None connected", more: "nothing gets through" };
  if (relay.look !== "on") return { look: "idle", word: "None connected", more: "until the relay answers" };
  if (!names.length) return { look: "idle", word: "None connected", more: "waiting for a device" };
  const most = body.limits?.sessions;
  return { look: "on", word: `${names.length} connected`, more: most ? `${plural(most, "session")} at most each` : "" };
}

// What the Devices station says under its name.
export function devicesSay(body: RemoteBody): string {
  const names = connected(body);
  if (names.length) return names.join(", ");
  const trusted = (body.devices ?? []).filter((d) => d.state === "trusted").length;
  return trusted ? `${trusted} trusted, none connected` : "No device paired yet";
}

// Away mode's time: until when, and what is left of it.
export function awayWords(body: RemoteBody, now: number): { title: string; left: string | null } {
  const away = body.away;
  if (!away?.on) return { title: "Away mode is off", left: null };
  if (!away.until) return { title: "Away mode is on", left: null };
  return { title: `Away mode is on until ${when(away.until, now)}`, left: away.until > now ? `${duration(away.until - now)} left` : "ending now" };
}

// A device's trust in words: "Trusted until 18 Feb, or 30 days unused", or a warning within a week.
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
export function sortDevices(devices: Device[]): { trusted: Device[]; gone: Device[] } {
  const used = (d: Device) => d.last_used ?? d.paired_at ?? 0;
  return {
    trusted: devices.filter((d) => d.state === "trusted").sort((a, b) => used(b) - used(a)),
    gone: devices.filter((d) => d.state !== "trusted").sort((a, b) => (b.revoked_at ?? b.trust_ends ?? 0) - (a.revoked_at ?? a.trust_ends ?? 0)),
  };
}

// What the Settings window's Remote access line says.
export function railSays(route: RemoteRoute | null, body: RemoteBody | null): string {
  if (route?.state === "away" || route?.state === "connecting") return route.until ? `Away until ${clockTime(route.until)}` : "Away mode on";
  if (route?.state === "unreachable") return "Relay unreachable";
  if (route?.state === "unknown") return "Status unknown";
  if (body && !body.installed) return "Not set up";
  return "Off";
}

// The settings history's rows for remote access: away mode on until a time, or off.
export interface RemoteChange { id: string; on: boolean; title: string; by: string | null; at: string }
export function remoteChanges(changes: { id: string; setting: string; new: string | null; by: string | null; at: number }[],
                              now: number): RemoteChange[] {
  return changes.filter((c) => c.setting === "away").sort((a, b) => b.at - a.at).map((c) => {
    const until = Number(c.new), on = c.new !== "off" && c.new !== null && Number.isFinite(until) && until > 0;
    return { id: c.id, on, by: c.by, at: dayTime(c.at, now),
             title: on ? `Away mode on until ${dayTime(until, now)}` : "Away mode off" };
  });
}
