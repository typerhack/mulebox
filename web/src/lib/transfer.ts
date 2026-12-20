// A transfer through the relay, as the node counts it (`transfer`, coordinator/transfers.py,
// M27.21), in the words the waiting row and the job's page say it (design-system/m27/, the
// owner's pick: A's line in the list, the route on the page). Nothing here judges a transfer
// beyond the one line the mockups drew: no byte for STALL_S while it moves is "stalled".

import { bytes, duration } from "./format";
import type { Transfer } from "./types";

export const STALL_S = 30;

export interface TransferView {
  up: boolean;                 // toward the node: an upload or a delta; else a fetch
  word: string;                // "Sending", "Sending changed files", "Fetching"
  device: string;              // "alice-laptop", or "the dev machine" when not named
  share: number | null;        // percent of the whole; null when the whole is not known
  amount: string;              // "12.4 of 40.2 MB"
  speed: string | null;        // "96.0 KB/s", from the node's own last 20 s
  left: string | null;         // "4m 50s", only with a speed and a whole
  phase: "moving" | "started" | "stalled" | "dropped" | "done";
  quiet: string | null;        // "34 s" for a stalled or dropped one
  resumes: number;
}

const seconds = (s: number) => (s < 90 ? `${Math.round(s)} s` : duration(s));

// "12.4 of 40.2 MB" when both share a unit, as one reads it; else each with its own.
function ofTotal(done: number, total: number | null | undefined): string {
  if (typeof total !== "number" || total <= 0) return `${bytes(done)} so far`;
  const [number, unit] = bytes(done).split(" "), whole = bytes(total);
  return whole.endsWith(` ${unit}`) ? `${number} of ${whole}` : `${bytes(done)} of ${whole}`;
}

export function transferView(t: Transfer | null | undefined): TransferView | null {
  if (!t || typeof t.bytes !== "number") return null;
  const up = t.kind !== "download";
  const total = typeof t.total === "number" && t.total > 0 ? t.total : null;
  const speed = typeof t.bytes_s === "number" && t.bytes_s > 0 ? t.bytes_s : null;
  const quietS = t.quiet_s ?? 0;
  const phase: TransferView["phase"] = t.state === "done" ? "done"
    : t.state === "dropped" ? "dropped"
    : quietS >= STALL_S ? "stalled"
    : speed === null ? "started" : "moving";
  return {
    up,
    word: !up ? "Fetching" : t.kind === "delta" ? "Sending changed files" : "Sending",
    device: t.device || "the dev machine",
    share: total === null ? null : Math.min(100, (t.bytes * 100) / total),
    amount: ofTotal(t.bytes, total),
    speed: phase === "moving" && speed !== null ? `${bytes(speed)}/s` : null,
    left: phase === "moving" && speed !== null && total !== null
      ? duration(Math.max(0, (total - t.bytes) / speed)) : null,
    phase,
    quiet: phase === "stalled" || phase === "dropped" ? seconds(quietS) : null,
    resumes: t.resumes ?? 0,
  };
}

// The transfer worth showing on a waiting row: an upload of a job still arriving, or one that
// just arrived. A fetch belongs to a finished job's page, never to the waiting list.
export const sendingOf = (t: Transfer | null | undefined) => {
  const view = transferView(t);
  return view && view.up ? view : null;
};
