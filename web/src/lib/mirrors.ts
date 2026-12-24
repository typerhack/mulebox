// Docker mirrors in the words of the Settings window (M16.17, the owner's pick: option B of
// docs/design-system/m16/mirrors.html; the server: dashboard/mirrors_api.py). One list for every
// node, Docker Hub alone until changed, and a project's own, which goes first: a job's order is
// its project's list, then every node's entries that list does not name (common/image_sources.py,
// `resolve`). An address is checked here as the node checks it, so the reason stands under the
// field while it is typed; the node checks again on Save.

import { plural } from "./format";
import type { Maker } from "./gate";

export const HUB = "docker.io";
export const MAX = 10;
const MAX_LENGTH = 200;
const HUB_NAMES = new Set([HUB, "hub", "dockerhub", "docker-hub", "docker hub", "index.docker.io",
                           "registry-1.docker.io", "registry.hub.docker.com"]);
const LABEL = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
const PATH = /^[a-z0-9]+([._-][a-z0-9]+)*(\/[a-z0-9]+([._-][a-z0-9]+)*)*$/;

export interface MirrorChange { project: string | null; sources: string[] | null; by?: Maker | null; origin?: string | null; at: number }
export interface MirrorsBody {
  node: string[];
  node_set: boolean;
  projects: Record<string, string[]>;
  known: string[];
  changes: MirrorChange[];
  now: number;
}

// A project's own list as stored, or null: read as the body's own key only, so a project named
// like an object's built-in (`constructor`) is still a project.
export const storedOwn = (body: MirrorsBody, project: string): string[] | null =>
  (Object.hasOwn(body.projects, project) && Array.isArray(body.projects[project]) ? body.projects[project] : null);

// The parts of the category in the list: every node's, a project's own, and adding one.
export const NODE_PART = "*";
export const NEW_PART = "+";

const isHost = (name: string) => {
  const labels = name.split(".");
  return name.length <= 253 && (labels.length > 1 || name === "localhost") && labels.every((label) => LABEL.test(label));
};

// The source as the node keeps it, or why it cannot be one (the node's own reasons).
export function normalize(typed: string): { source: string } | { why: string } {
  const text = typed.trim();
  if (!text) return { why: "" };
  if (text.length > MAX_LENGTH) return { why: `An address is at most ${MAX_LENGTH} characters.` };
  let lowered = text.toLowerCase();
  if (lowered.startsWith("http://")) return { why: "Docker pulls over https only. Leave out `http://`; a mirror without https cannot be used." };
  lowered = lowered.replace(/^https:\/\//, "").replace(/\/+$/, "");
  if (HUB_NAMES.has(lowered)) return { source: HUB };
  if (/\s/.test(lowered)) return { why: "An address has no spaces." };
  const [host, ...rest] = lowered.split("/");
  const [name, port, extra] = host.split(":");
  const portOk = port === undefined || (/^\d+$/.test(port) && Number(port) > 0 && Number(port) < 65536);
  if (!isHost(name) || !portOk || extra !== undefined) {
    return { why: "Not a registry address. Write a host, with a port or a path if it has one, such as `mirror.example.com:5000/hub`." };
  }
  if (rest.length && !PATH.test(rest.join("/"))) return { why: "The part after the host must be a path, such as `/hub`." };
  return { source: lowered };
}

// What adding `typed` to `list` would be: the source, or why not.
export function addable(typed: string, list: string[]): { source: string } | { why: string } {
  const found = normalize(typed);
  if ("why" in found) return found;
  const at = list.indexOf(found.source);
  if (at >= 0) return { why: `Already in this list, at ${at + 1}.` };
  if (list.length >= MAX) return { why: `A list holds at most ${MAX} sources. Remove one first.` };
  return found;
}

// A job's order: the project's own list, then every node's entries it does not name.
export const orderOf = (own: string[], node: string[]) => [...own, ...node.filter((source) => !own.includes(source))];

export const kindOf = (source: string) => (source === HUB ? "Docker Hub" : "");
export const listName = (part: string) => (part === NODE_PART ? "every node's list" : `${part}'s list`);

// The category's state in the list: "Docker Hub alone", "1 mirror, 2 project lists".
export function summary(body: MirrorsBody | null, node: string[] | null, lists: number): string {
  if (!body || !node) return "Reading";
  const mirrors = node.filter((source) => source !== HUB).length;
  if (!mirrors && !lists && node.includes(HUB)) return "Docker Hub alone";
  const hub = node.includes(HUB) ? "" : ", no Docker Hub";
  return `${plural(mirrors, "mirror")}${hub}, ${plural(lists, "project list")}`;
}

// Who made a change: the owner on the dashboard, an agent, or mulebox in a terminal.
export function whoText(change: Pick<MirrorChange, "by" | "origin"> & Partial<MirrorChange>): { kind: "dashboard" | "agent" | "terminal"; text: string } {
  const by = change.by;
  if (change.origin === "dashboard") return { kind: "dashboard", text: "The owner, on the dashboard" };
  if (by?.agent) return { kind: "agent", text: `${by.agent}${by.machine ? ` on ${by.machine}` : ""}, an agent` };
  const where = by?.machine ?? (change.origin?.startsWith("device ") ? change.origin.slice(7) : null);
  return { kind: "terminal", text: where ? `mulebox in a terminal on ${where}` : "mulebox in a terminal" };
}

const named = (items: string[]) => items.map((item) => `\`${item}\``).join(", ");

// What a change did, from the list before it (the change of the same list that came earlier).
export function changeText(change: MirrorChange, before: MirrorChange | undefined): string {
  const node = change.project === null;
  const whose = node ? "every node's list" : `${change.project}'s list`;
  const now = change.sources, then = before ? before.sources : node ? [HUB] : null;
  if (!now) return node ? "Gave every node Docker Hub alone again" : `Took away ${change.project}'s own list; it uses every node's`;
  if (!then) return `Gave ${change.project} its own list: ${named(now)}`;
  const added = now.filter((s) => !then.includes(s)), gone = then.filter((s) => !now.includes(s));
  const keeps = (list: string[], left: string[]) => list.filter((source) => left.includes(source)).join(" ") === left.join(" ");
  if (added.length === 1 && !gone.length && keeps(now, then)) return `Added \`${added[0]}\` to ${whose}, at ${now.indexOf(added[0]) + 1}`;
  if (gone.length === 1 && !added.length && keeps(then, now)) return `Removed \`${gone[0]}\` from ${whose}`;
  if (!added.length && !gone.length && now.join() !== then.join()) {
    const shift = (s: string) => Math.abs(now.indexOf(s) - then.indexOf(s));
    const moved = now.reduce((best, s) => (shift(s) > shift(best) ? s : best), now[0]);
    return `Moved \`${moved}\` to ${now.indexOf(moved) + 1} in ${whose}`;
  }
  return `Set ${whose} to ${named(now)}`;
}

// A body is the mirrors' only when it has its shape: an older node answers 404.
export const isMirrors = (body: unknown): body is MirrorsBody =>
  typeof body === "object" && body !== null && Array.isArray((body as MirrorsBody).node)
  && typeof (body as MirrorsBody).projects === "object" && Array.isArray((body as MirrorsBody).changes);
