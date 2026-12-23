// "Active now" on the Remote access page (M27.10, page B): one row per transfer through the relay,
// from the queue's jobs (`transfer`, M27.21), then a "Connected, idle" row for each connected
// device with nothing moving. A device following logs live (`service.held`'s `watches`) gets a
// "Following a log" row in place of its idle one.

import { duration } from "./format";
import { transferView, type TransferView } from "./transfer";
import type { Job, QueueSnapshot } from "./types";
import type { RemoteBody } from "./remote";

export type ActiveRow =
  | { kind: "transfer"; device: string; job: Job; view: TransferView }
  | { kind: "watching"; device: string; logs: number }
  | { kind: "idle"; device: string; since: number | null };

export function activeRows(snapshot: QueueSnapshot | null, body: RemoteBody): ActiveRow[] {
  const jobs = snapshot ? [...snapshot.running, ...snapshot.queued, ...snapshot.recent] : [];
  const moving: ActiveRow[] = [];
  for (const job of jobs) {
    const view = transferView(job.transfer);
    if (!view || view.phase === "done") continue;
    moving.push({ kind: "transfer", device: job.transfer?.device || job.via_relay || view.device, job, view });
  }
  const watching: ActiveRow[] = [];
  const nodes = new Set((body.nodes ?? []).map((node) => node.name));  // theirs are lines of the board
  for (const held of body.service?.held ?? []) {
    if (!held.device || nodes.has(held.device) || !(held.watches > 0) || watching.some((row) => row.device === held.device)) continue;
    watching.push({ kind: "watching", device: held.device, logs: held.watches });
  }
  const busy = new Set([...moving, ...watching].map((row) => row.device));
  const idle: ActiveRow[] = [];
  const seen = new Set(nodes);
  for (const session of body.service?.sessions ?? []) {
    if (!session.device || busy.has(session.device) || seen.has(session.device)) continue;
    seen.add(session.device);
    idle.push({ kind: "idle", device: session.device, since: session.since ?? null });
  }
  return [...moving, ...watching, ...idle];
}

// "1 log live", "3 logs live".
export const logsLive = (logs: number) => `${logs} ${logs === 1 ? "log" : "logs"} live`;

// "Uploading a snapshot", "Sending changed files", "Fetching files".
export const doingOf = (view: TransferView) =>
  (!view.up ? "Fetching files" : view.word === "Sending" ? "Uploading a snapshot" : view.word);

// The count beside the heading: "2 devices, 2 transfers".
export function activeCount(rows: ActiveRow[]): string {
  const devices = new Set(rows.map((row) => row.device)).size;
  const transfers = rows.filter((row) => row.kind !== "idle").length;
  const one = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  return `${one(devices, "device")}, ${one(transfers, "transfer")}`;
}

// What an idle session's row says: "for 3m 05s, nothing moving".
export const idleFor = (since: number | null, now: number) =>
  (since && now - since >= 1 ? `for ${duration(now - since)}, nothing moving` : "nothing moving");
