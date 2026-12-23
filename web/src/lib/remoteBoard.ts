// The lines board on top of the Remote access page (M27.11; A of docs/design-system/m27/
// route-map.html, the owner's pick): a row and a line into the relay for each machine away, under
// the switch that lets it in, one link from the relay to home, and home as a closed box. A line
// carries beads only while bytes move on it, as home counts them. Nothing here is guessed: with the
// relay out of reach every machine is "Not known". Idle machines, and those not connected, past two
// in a group are one row (`fold`).

import { ago, bytes, duration, jobHref, plural } from "./format";
import { byRelay, relayLink, sortDevices, when, type Device, type FarJob, type FarNode, type RemoteBody } from "./remote";
import { transferView } from "./transfer";
import type { Job, Machine, QueueSnapshot } from "./types";

export type RowState = "move" | "up" | "off" | "unknown" | "warn";
export type RowIcon = "up" | "down";      // what moves, as the arrow of an upload or a download
export type Flow = "home" | "away";       // which way bytes move now
export interface BoardRow {
  names: string[];
  kind: "device" | "node";
  state: RowState;
  icon?: RowIcon;
  word: string;
  more: string;
  job?: { href: string; label: string };
  bytes?: string;
  flow?: Flow;
}

// Bytes counted this lately still move: the coordinator writes a count every second, a log line
// comes when the job says one.
export const MOVING_S = 10;
export const FOLD_OVER = 2;
const DROPPED = "goes on by itself when the relay is back";

const label = (job: { project?: string | null; job?: string | null }) => [job.project, job.job].filter(Boolean).join(", ");
const link = (job: { job_id: string; project?: string | null; job?: string | null }) => ({ href: jobHref(job as Job), label: label(job) || "its job" });
const back = (at: number | null | undefined, now: number) => (at ? `last here ${ago(at, now)}` : "not here yet");

function deviceRow(device: Device, jobs: Job[], body: RemoteBody, now: number): BoardRow {
  const row = { names: [device.name], kind: "device" as const };
  const mine = jobs.filter((job) => (job.transfer?.device || job.via_relay) === device.name)
    .map((job) => ({ job, view: transferView(job.transfer) })).filter((one) => one.view && one.view.phase !== "done");
  const moving = mine.find((one) => one.view!.phase === "moving" || one.view!.phase === "started") ?? mine[0];
  const link_ = relayLink(body, now);
  if (link_.look !== "on") {
    const stopped = moving && moving.view!.up ? `its upload stopped at ${moving.view!.amount} and ${DROPPED}` : null;
    return { ...row, state: "unknown", word: "Not known", more: stopped ?? UNKNOWN[link_.look] };
  }
  if (moving) {
    const view = moving.view!, others = mine.length > 1 ? `and ${plural(mine.length - 1, "more transfer")}` : "";
    const quiet = view.phase === "stalled" || view.phase === "dropped";
    const flows = !quiet && (moving.job.transfer?.quiet_s ?? 0) <= MOVING_S;
    return { ...row, state: quiet ? "warn" : "move", icon: view.up ? "up" : "down", job: link(moving.job), bytes: view.amount,
             word: view.phase === "stalled" ? "Stalled" : view.phase === "dropped" ? "Dropped"
               : !view.up ? "Fetching files" : view.word === "Sending" ? "Uploading a snapshot" : view.word,
             more: quiet ? `no bytes for ${view.quiet}` : others, ...(flows ? { flow: view.up ? "home" as const : "away" as const } : {}) };
  }
  const session = (body.service?.sessions ?? []).find((s) => s.device === device.name);
  if (!session) return { ...row, state: "off", word: "Not connected", more: back(device.last_used, now) };
  const logs = (body.service?.held ?? []).find((h) => h.device === device.name)?.watches ?? 0;
  return { ...row, state: "up", word: "Connected", more: logs ? `following ${plural(logs, "log")}` : session.since ? `idle, since ${when(session.since, now)}` : "idle" };
}
const UNKNOWN = {
  down: "home sees no one while the relay is out of reach", trying: "until the relay answers",
  idle: "until the gateway reports again", on: "",
};

const moves = (count: { quiet_s: number } | null | undefined) => Boolean(count && count.quiet_s <= MOVING_S);
function nodeRow(node: FarNode, body: RemoteBody, now: number): BoardRow {
  const row = { names: [node.name], kind: "node" as const };
  const jobs = node.jobs ?? [], on: FarJob | undefined = jobs.find((job) => moves(job.snapshot) || moves(job.log)) ?? jobs[0];
  const look = relayLink(body, now).look;
  if (look !== "on") {
    return { ...row, state: "unknown", word: "Not known", ...(on ? { job: link(on) } : {}),
             more: on && look === "down" ? "its job runs on; the log is kept there until the relay is back" : UNKNOWN[look] };
  }
  if (!node.online) return { ...row, state: "off", word: node.last_seen ? "Offline" : "Not connected", more: node.last_seen ? `last seen ${ago(node.last_seen, now)}` : "paired, not here yet" };
  if (!on) return { ...row, state: "up", word: "Connected", more: `free, ${plural(node.slots ?? 1, "slot")}` };
  const run = [on.started_at ? `running ${duration(now - on.started_at)}` : "", jobs.length > 1 ? `and ${plural(jobs.length - 1, "more job")}` : ""].filter(Boolean).join(", ");
  if (moves(on.snapshot)) {
    const { bytes: sent, total } = on.snapshot!;
    return { ...row, state: "move", icon: "down", word: "Taking a snapshot", more: "", job: link(on), flow: "away",
             bytes: total ? `${bytes(sent)} of ${bytes(total)}` : `${bytes(sent)} so far` };
  }
  if (moves(on.log)) return { ...row, state: "move", icon: "up", word: "Sending a job's log", more: run, job: link(on), flow: "home", bytes: `${bytes(on.log!.bytes)} so far` };
  return { ...row, state: "up", word: "Running a job", more: run || "starting", job: link(on) };
}

// Past two idle ones in a group, one row names them all; the same for those not connected. A line
// that moves, has a job or has trouble keeps its own.
export function fold(rows: BoardRow[]): BoardRow[] {
  const quiet = (state: RowState) => rows.filter((row) => row.state === state && !row.job && !row.more.startsWith("following"));
  const out = [...rows];
  for (const [state, word, more] of [["up", "connected", "idle"], ["off", "not connected", ""]] as const) {
    const some = quiet(state);
    if (some.length <= FOLD_OVER) continue;
    out.splice(out.indexOf(some[0]), 1, { names: some.flatMap((row) => row.names), kind: some[0].kind, state, word: `${some.length} ${word}`, more });
    for (const row of some.slice(1)) out.splice(out.indexOf(row), 1);
  }
  return out;
}

export interface Group { rows: BoardRow[]; on: boolean; none: string | null }
const allJobs = (queue: QueueSnapshot | null) => (queue ? [...queue.running, ...queue.queued, ...queue.recent] : []);
const joined = (names: string[], kind: BoardRow["kind"], word: string, more: string): BoardRow[] =>
  (names.length ? [{ names, kind, state: "off", word, more }] : []);

export function devicesGroup(body: RemoteBody, queue: QueueSnapshot | null, now: number): Group {
  const { trusted } = sortDevices(body.devices ?? []), on = Boolean(body.away?.on);
  const none = trusted.length ? null : "No dev machine is paired yet. At home: `mulebox remote pair`.";
  if (!on) return { on, none, rows: joined(trusted.map((d) => d.name), "device", "Not connected", `${trusted.length} paired, ${back(trusted[0]?.last_used, now)}`) };
  return { on, none, rows: trusted.map((device) => deviceRow(device, allJobs(queue), body, now)) };
}

export function nodesGroup(body: RemoteBody, now: number): Group {
  const { trusted } = sortDevices(body.nodes ?? []), on = Boolean(body.far?.on);
  const none = trusted.length ? null : "No node in another place is paired. One takes jobs through the relay, for the projects you pick: `mulebox remote add-node`.";
  if (!on) return { on, none, rows: joined(trusted.map((d) => d.name), "node", "Not let in", `${trusted.length} paired`) };
  return { on, none, rows: trusted.map((node) => nodeRow(node, body, now)) };
}

// Which way bytes move on the one link home has: towards home when any do, else away from it.
export const homeFlow = (rows: BoardRow[]): Flow | undefined =>
  (rows.some((row) => row.flow === "home") ? "home" : rows.find((row) => row.flow)?.flow);
export const bothWays = (rows: BoardRow[]) => new Set(rows.map((row) => row.flow).filter(Boolean)).size > 1;

// What the coordinator does for those lines now: "Taking dev-1's snapshot, keeping office-1's log."
export function homeSays(body: RemoteBody, rows: BoardRow[], now: number): string {
  if (!byRelay(body)) return "Reached from home only.";
  if (relayLink(body, now).look !== "on") return "Jobs from home run as always.";
  const said = rows.filter((row) => row.flow).map((row) => (row.kind === "device"
    ? row.flow === "home" ? `taking ${row.names[0]}'s files` : `sending ${row.names[0]} its files`
    : row.flow === "home" ? `keeping ${row.names[0]}'s log` : `sending ${row.names[0]} a snapshot`));
  if (!said.length) return "Nothing moving now.";
  const text = said.join(", ");
  return `${text[0].toUpperCase()}${text.slice(1)}.`;
}

// The nodes at home, each with what it runs, never a node in another place.
export function homeNodes(machines: Machine[], body: RemoteBody): { name: string; says: string }[] {
  const far = new Set((body.nodes ?? []).map((node) => node.name));
  return machines.filter((m) => !far.has(m.name)).map((m) => ({
    name: m.name,
    says: m.state === "offline" ? "Offline"
      : m.jobs.length ? m.jobs.map((job) => `${label(job) || "a job"}${job.via_relay ? `, from ${job.via_relay}` : ""}`).join("; ")
      : `Free, ${plural(m.slots, "slot")}`,
  }));
}
