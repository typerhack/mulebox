// Whether the nodes reach the internet (M33.16; docs/design-system/m33/internet.html, option A),
// without React. Each node's worker checks a few hosts every 30 s and reports it
// (mulebox/common/internet.py); a report older than 90 s comes as `stale`, its state unknown.
// The header's mark sums the online nodes: red only when none reaches anything, amber for
// anything between, naming the node; an offline node is not counted, and with every node
// offline, or none that reported, it is not known, never connected.

import { clockTime } from "./format";
import type { Machine } from "./types";

export type NetState = "connected" | "out" | "partly" | "unknown";
export interface NetHost { host: string; use: string; ok: boolean | null; ms: number | null; error: string | null; since: number | null }
export interface Internet {
  state: NetState;
  since: number | null;
  checked_at: number | null;
  round: number;
  answers?: number;     // asks to check now answered by a round that started after them
  boot?: number | null; // when this run of the worker started: a new one counts answers anew
  every_s: number | null;
  hosts: NetHost[];
  stale?: boolean;      // too old to say anything about now; `said` is what it said then
  said?: NetState;
}

// What a job wants each host for, and its name in a sentence.
export const USES: Record<string, { what: string; name: string }> = {
  "docker-hub": { what: "Docker Hub, images", name: "Docker Hub" },
  pypi: { what: "Python packages", name: "PyPI" },
  npm: { what: "npm packages", name: "npm" },
  github: { what: "Checkouts and runners", name: "GitHub" },
  mirror: { what: "Docker mirror, images", name: "the Docker mirror" },
};
export const purposeOf = (host: NetHost) => USES[host.use] ?? { what: "", name: host.host };

export const internetOf = (m: Machine): Internet | null => (m.state === "offline" ? null : m.internet ?? null);
export const netState = (m: Machine): NetState => internetOf(m)?.state ?? "unknown";

// "a, b and c".
export function andList(items: string[]): string {
  return items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}
const at = (seconds: number | null | undefined) => (seconds ? ` since ${clockTime(seconds)}` : "");
export const outHosts = (net: Internet) => net.hosts.filter((h) => h.ok === false);
export const upHosts = (net: Internet) => net.hosts.filter((h) => h.ok === true);
const names = (hosts: NetHost[]) => andList(hosts.map((h) => h.host));
const firstUpper = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

// One node's sentence: what is out and since when.
export function nodeSentence(m: Machine): string {
  const net = internetOf(m);
  if (m.state === "offline") return `${m.name} is offline`;
  if (!net) return `${m.name} does not say whether it reaches the internet`;
  if (net.stale) return `Not known: ${m.name} last reported at ${net.checked_at ? clockTime(net.checked_at) : "an unknown time"}`;
  switch (net.state) {
    case "out": return `${m.name} has no internet${at(net.since)}`;
    case "partly": return `${firstUpper(andList(outHosts(net).map((h) => purposeOf(h).name)))} out of reach${at(net.since)}`;
    case "connected": return `${m.name} reaches the internet`;
    default: return `${m.name} has not checked yet`;
  }
}

export interface NetSummary {
  state: NetState;
  short: string;       // in the bar under 1361 px
  long: string;        // in the bar from 1361 px
  tip: string;         // the tooltip and the mark's name
  online: Machine[];
  wrong: Machine[];    // online nodes that do not reach it all
}

export function summarize(machines: Machine[]): NetSummary {
  const online = machines.filter((m) => m.state !== "offline");
  const known = online.filter((m) => netState(m) !== "unknown");
  const wrong = known.filter((m) => netState(m) !== "connected");
  const unknown = online.filter((m) => netState(m) === "unknown").map((m) => m.name);
  const base = { online, wrong };
  const notKnown = unknown.length ? `; ${andList(unknown)} not known` : "";
  if (!known.length) {
    const one = online.length === 1 ? online[0] : null;
    const tip = !online.length ? "Internet not known: no node is online"
      : one ? (internetOf(one)?.stale ? nodeSentence(one) : `Internet not known: ${one.name} has not said`)
      : "Internet not known: no online node has said";
    return { ...base, state: "unknown", short: "", long: "Internet not known", tip };
  }
  const fine = known.filter((m) => netState(m) === "connected").map((m) => m.name);
  if (!wrong.length) {
    const tip = `${andList(fine)} reach${fine.length === 1 ? "es" : ""} the internet${notKnown}`;
    return { ...base, state: "connected", short: "", long: "", tip };
  }
  // Red only when every online node is known to have none: a node not known may reach it.
  if (!unknown.length && known.every((m) => netState(m) === "out")) {
    const since = Math.max(...known.map((m) => internetOf(m)?.since ?? 0)) || null;
    const tried = andList([...new Set(known.flatMap((m) => internetOf(m)?.hosts.map((h) => h.host) ?? []))]);
    return { ...base, state: "out", short: "No internet", long: `No internet${at(since)}`, tip: `No internet${at(since)}. Tried ${tried}` };
  }
  if (online.length === 1) {   // one node, some hosts out
    const net = internetOf(known[0]) as Internet, long = nodeSentence(known[0]);
    return { ...base, state: "partly", short: "Partly", long: long.replace(/ since .*$/, ""),
             tip: `${long}. ${names(upHosts(net))} answer${upHosts(net).length === 1 ? "s" : ""}` };
  }
  const reach = fine.length ? ` ${andList(fine)} reach${fine.length === 1 ? "es" : ""} it` : "";
  if (wrong.length === 1) {
    const node = wrong[0];
    const long = netState(node) === "out" ? `${node.name} has no internet` : `${node.name}: ${nodeSentence(node).replace(/ since .*$/, "")}`;
    const tail = [reach.trim(), unknown.length ? `${andList(unknown)} not known` : ""].filter(Boolean).join("; ");
    return { ...base, state: "partly", short: node.name, long, tip: `${nodeSentence(node)}.${tail ? ` ${tail}` : ""}` };
  }
  const outs = wrong.filter((m) => netState(m) === "out").length;
  const how = outs === wrong.length ? "without internet" : outs === 0 ? "partly connected" : "partly connected or without internet";
  const long = `${wrong.length} of ${online.length} nodes ${how}`;
  return { ...base, state: "partly", short: `${wrong.length} of ${online.length}`, long, tip: `${long}: ${andList(wrong.map((m) => m.name))}${notKnown}` };
}

// "Checked 12 s ago, again every 30 s".
export function checkedLine(checkedAt: number | null, everyS: number | null, now: number): string {
  if (!checkedAt) return "Not checked yet";
  const gone = Math.max(0, Math.round(now - checkedAt));
  const when = gone < 90 ? `${gone} s ago` : `at ${clockTime(checkedAt)}`;
  return `Checked ${when}${everyS ? `, again every ${Math.round(everyS)} s` : ""}`;
}

// How a host answered, in a few words: "84 ms", "no answer", "answered at 10:39".
export function answerText(host: NetHost, stale: boolean, checkedAt: number | null): string {
  if (stale) return host.ok === null ? "not known" : `${host.ok ? "answered" : "no answer"} at ${checkedAt ? clockTime(checkedAt) : "?"}`;
  if (host.ok !== false && host.error) return `${host.error}, once`;   // one failed round changes nothing
  if (host.ok === null) return "not checked yet";
  if (host.ok === false) return host.error ?? "no answer";
  return host.ms === null ? "answers" : `${Math.round(host.ms)} ms`;
}
