// Node settings for the stand-in API (docs/interfaces-m2.md, Node settings): what each node
// has, a change that waits, and the suggestion. A saved change is pending for a few seconds,
// as a node on another machine takes it with its next check-in, then it is what the node has.

import { SETTINGS_SCENE } from "./scenes.ts";

interface Row { name: string; slots: number; state: string; cores?: number | null; version?: string | null; jobs: unknown[] }
const DISK = { keep_free: "10%", unused_days: 7, keep_latest: true, idle_days: 14,
               auto_clean: true, docker_clean: true, max_size: "OFF", warn_size: "50GB", min_free: "5GB" };
// Room kept for the owner (1.38): build-1, the dashboard's host, is also someone's PC.
const ROOM = { boosts: 1, downloads: 2, keep_cores: 0, keep_memory: "0GB" };
const OWNERS_PC = { boosts: 2, downloads: 2, keep_cores: 2, keep_memory: "4GB" };
const DISK_KEYS = [...Object.keys(ROOM), ...Object.keys(DISK)];
const SINCE_126 = ["auto_clean", "docker_clean", "max_size", "warn_size", "min_free"];
interface Kept { disk: Record<string, unknown>; priority: string; dev: boolean; pending: Record<string, unknown> | null; since: number | null; error: string | null; old: boolean }
const SIZE = /^\s*(off|\d+(\.\d+)?\s*(MB|GB|TB))\s*$/i;

const TAKES_MS = 6000;
const PRIORITIES = ["preferred", "normal", "fallback"];
const scene = process.env.MULEBOX_MOCK_SCENE === "settings" ? SETTINGS_SCENE : {};
const kept = new Map<string, Kept>();

function of(row: Row): Kept {
  let found = kept.get(row.name);
  if (!found) {
    const start = scene[row.name] ?? {};
    // `pre126`: a node on 1.24 or 1.25, with the first four disk settings only.
    const disk: Record<string, unknown> = { ...(row.name === "build-1" ? OWNERS_PC : ROOM), ...DISK,
                                            ...(start.disk as Record<string, unknown> | undefined) };
    if (start.pre126) for (const key of SINCE_126) delete disk[key];
    found = { disk, priority: "normal", dev: Boolean(start.dev), pending: (start.pending as Kept["pending"]) ?? null, since: start.pending ? Date.now() / 1000 - 40 : null,
              error: (start.error as string) ?? null, old: Boolean(start.old) };
    kept.set(row.name, found);
  }
  return found;
}

// A machine's row with the fields the settings add to it; a node in dev mode shows as `dev`
// with no slot free, as the coordinator gives it (dashboard/machines.py).
export const withSettings = <T extends Row & { free_slots?: number }>(row: T) => {
  const has = of(row), dev = has.dev && row.state !== "offline";
  return { ...row, priority: has.old ? null : has.priority, settings_pending: Boolean(has.pending),
           ...(dev ? { state: "dev", free_slots: 0 } : {}) };
};

function view(row: Row, editable: boolean) {
  const has = of(row), cores = row.cores ?? 8, memory = cores * 2;
  return {
    worker: row.name, online: row.state !== "offline", draining: row.state === "draining", version: has.old ? "1.14.5" : row.version,
    running: row.jobs.length, applies: !has.old, current: has.old ? null : { slots: row.slots, priority: has.priority, dev: has.dev, ...has.disk },
    pending: has.pending, pending_since: has.since, error: has.pending ? has.error : null,
    suggested: { slots: Math.max(1, Math.min(Math.floor(cores / 4), Math.floor(memory / 6))),
                 reason: `${cores} cores and ${memory} GB of memory, at about 4 cores and 6 GB a job` },
    choices: { slots: { min: 1, max: 64 }, priority: PRIORITIES, dev: [false, true], boosts: { min: 1, max: row.slots }, downloads: { min: 1, max: 64 },
               keep_cores: { min: 0, max: cores }, keep_memory: { max_gb: memory }, keep_free: { max_share: 90 },
               unused_days: { min: 1, max: 365 }, keep_latest: [false, true], idle_days: { min: 1, max: 365 },
               min_free: { min_gb: 1, max_gb: 490 } },
    defaults: DISK, editable,
  };
}

// GET with `change` null, else a POST's body. `changed` is called when the node took a change.
export function answerSettings(row: Row, change: Record<string, unknown> | null, editable: boolean, changed: () => void) {
  const has = of(row);
  if (!change) return { status: 200, body: view(row, editable) };
  if (has.old) return { status: 409, body: `${row.name} has not reported its settings: it runs a mulebox older than this one; upgrade it first` };
  const slots = change.slots, priority = change.priority, dev = change.dev;
  if (slots !== undefined && !(Number.isInteger(slots) && (slots as number) >= 1 && (slots as number) <= 64)) return { status: 400, body: "slots must be a whole number from 1 to 64" };
  if (priority !== undefined && !PRIORITIES.includes(String(priority))) return { status: 400, body: "priority must be preferred, normal or fallback" };
  if (dev !== undefined && typeof dev !== "boolean") return { status: 400, body: "dev must be true or false" };
  for (const key of SINCE_126) {
    if (change[key] === undefined) continue;
    if (!(key in has.disk)) return { status: 409, body: `${row.name} runs a mulebox older than 1.26, which has no ${key}` };
    const flag = key.endsWith("_clean");
    if (flag ? typeof change[key] !== "boolean" : !SIZE.test(String(change[key]))) return { status: 400, body: `${key} must be ${flag ? "true or false" : "a size such as \"50GB\" or \"off\""}` };
    if (!flag) change[key] = String(change[key]).replace(/\s/g, "").toUpperCase();
  }
  if (dev === true && row.name === "build-1") return { status: 409, body: "dev mode is for other nodes: build-1 is the coordinator, which every job goes through" };
  const wanted: Record<string, unknown> = change.cancel ? {} : { ...has.pending };
  if (slots !== undefined) wanted.slots = slots;
  if (priority !== undefined) wanted.priority = priority;
  if (dev !== undefined) wanted.dev = dev;
  for (const key of DISK_KEYS) {
    if (change[key] !== undefined) wanted[key] = change[key];
    if (wanted[key] === has.disk[key]) delete wanted[key];
  }
  if (wanted.slots === row.slots) delete wanted.slots;
  if (wanted.priority === has.priority) delete wanted.priority;
  if (wanted.dev === has.dev) delete wanted.dev;
  const waits = Object.keys(wanted).length > 0;
  Object.assign(has, { pending: waits ? wanted : null, since: waits ? Date.now() / 1000 : null, error: null });
  if (waits && row.state !== "offline") {
    setTimeout(() => {
      if (has.pending !== wanted) return;  // changed or dropped meanwhile
      if (typeof wanted.slots === "number") row.slots = wanted.slots;
      if (typeof wanted.priority === "string") has.priority = wanted.priority;
      if (typeof wanted.dev === "boolean") has.dev = wanted.dev;
      for (const key of DISK_KEYS) if (wanted[key] !== undefined) has.disk[key] = wanted[key];
      Object.assign(has, { pending: null, since: null });
      changed();
    }, TAKES_MS);
  }
  return { status: 200, body: view(row, editable) };
}
