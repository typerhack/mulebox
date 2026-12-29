// The relay's row on the node's Remote access page (M36.2; option B of
// docs/design-system/m36/relay-on.html): its state in words, and what stands under it when something
// is wrong. From `GET /api/remote`. Times are Unix seconds.

import { duration } from "./format";
import { STALE_S, when, type RemoteBody } from "./remote";

export const ALWAYS = "always-v1";   // a gateway that opens its lock from here, always connected included
export const canTurnOn = (body: RemoteBody) => Boolean(body.features?.includes(ALWAYS));

export type RowLook = "off" | "trying" | "timed" | "always" | "lost" | "unknown";
export interface RowSays { look: RowLook; word: string; more: string }

const since = (at: number | null | undefined, now: number, word: string) => (at ? `${word} ${when(at, now)}.` : "");

export function rowSays(body: RemoteBody, now: number): RowSays {
  const { away, service } = body, until = away?.until ?? null;
  if (!away?.on) {
    return { look: "off", word: "Off", more: body.far?.on ? "It carries nodes in other places alone." : "Nothing from outside reaches the node through it." };
  }
  const still = away.always ? "It stays on until you turn it off." : until ? `Still on until ${when(until, now)}.` : "";
  if (!service?.running || typeof service.at !== "number" || now - service.at > STALE_S) {
    return { look: "unknown", word: "Status unknown", more: "The gateway's service has not reported." };
  }
  if (!service.connected) {
    return service.last_error ? { look: "lost", word: "Connection lost", more: `Trying again. ${still}`.trim() } : { look: "trying", word: "Connecting", more: "" };
  }
  if (away.always) return { look: "always", word: "Always connected", more: since(away.since ?? service.connected_since, now, "Since") };
  const left = until && until > now ? `${duration(until - now)} left. ` : "";
  return { look: "timed", word: until ? `On until ${when(until, now)}` : "On", more: `${left}${since(service.connected_since, now, "Connected since")}`.trim() };
}

// The relay stops by itself before the node's lock shuts: said by the relay, where it is new enough.
export function stopsSooner(body: RemoteBody, now: number): string | null {
  const stops = body.service?.relay_until, { on, always, until } = body.away ?? { on: false };
  if (!on || !stops || stops <= now || (!always && (!until || until <= stops + 60))) return null;
  return `The relay stops at ${when(stops, now)}, ${always || !until ? "though the node stays always connected" : `before your ${when(until, now)}`}.`;
}

// The refusals after which "Turn on anyway" makes sense: the relay did not answer, no code was spent.
export const RELAY_SILENT = new Set(["remote.relay_off", "remote.relay_unreachable"]);
