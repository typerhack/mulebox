// The gateway's two logs for the `remote` scenes' Audit log tab (M27.10 part 2), as
// `GET /api/remote/audit` gives them: newest first, `?before=<at>` for earlier ones. Pages of 8
// here (the gateway gives 100), so "Show earlier" is seen. Every name and address is an example.

import { isRemote } from "./remote.ts";

const PAGE = 8;
const MIN = 60, HOUR = 3600, DAY = 86400;
type Entry = Record<string, unknown>;

function entries(now: number): Entry[] {
  const at = (ago: number) => Math.round(now - ago);
  const ask = (ago: number, device: string, op: string, more: Entry = {}) =>
    ({ at: at(ago), event: "request", log: "requests", device, op, outcome: "done", exit: 0, ...more });
  return [
    ask(6, "build-far", "rpc", { message: "claim" }),
    ask(9, "build-far", "rpc-download", { project: "example-app", digest: "9c41e07a5d2b" }),
    { at: at(12), event: "nodes_on", log: "pairing", by: "the owner's ssh login from 192.168.1.50" },
    ask(18, "alice-laptop", "rpc", { message: "submit", project: "example-app", digest: "9c41e07a5d2b" }),
    ask(5 * MIN, "alice-desktop", "rpc-download-files", { project: "example-api" }),
    ask(15 * MIN, "alice-mini", "rpc", { message: "submit", project: "example-docs", outcome: "refused", exit: 2, error: "remote.project_not_allowed" }),
    ask(19 * MIN, "alice-laptop", "rpc", { message: "node_settings", outcome: "refused", exit: 2, error: "remote.not_allowed" }),
    { at: at(37 * MIN), event: "code_wrong", log: "pairing", device: "alice-laptop", by: "the owner on the dashboard" },
    ask(46 * MIN, "alice-laptop", "rpc", { message: "logs", project: "example-app" }),
    { at: at(52 * MIN), event: "session_open", log: "requests", device: "alice-laptop", from: "203.0.113.24" },
    { at: at(70 * MIN), event: "session_refused", log: "requests", device: "SHA256:0d4c19aa", from: "198.51.100.7", error: "remote.not_paired" },
    { at: at(2 * HOUR), event: "session_end", log: "requests", device: "alice-desktop", from: "203.0.113.24", error: "the device closed the session" },
    { at: at(3 * HOUR), event: "away_on", log: "pairing", by: "alice-laptop at home", detail: String(Math.round(now + 9 * HOUR)) },
    { at: at(DAY), event: "compose_set", log: "pairing", device: "alice-laptop", by: "the owner on the dashboard", detail: "compose from away: example-app" },
    { at: at(2 * DAY), event: "limits_set", log: "pairing", by: "the owner on the dashboard", detail: JSON.stringify({ sessions: 8, uploads: 2, upload_bytes: 2147483648, watches: 8, queued_jobs: 20 }) },
    { at: at(20 * DAY), event: "revoked", log: "pairing", device: "alice-old-laptop", by: "the owner on the dashboard" },
    { at: at(30 * DAY), event: "paired", log: "pairing", device: "alice-laptop", by: "home", detail: "2FA set up" },
  ];
}

export function remoteAudit(before: string | null, whole = false): { entries: Entry[]; more: boolean } {
  if (whole) return { entries: entries(Date.now() / 1000), more: false };
  if (!isRemote || process.env.MULEBOX_MOCK_SCENE === "remote-none") return { entries: [], more: false };
  const all = entries(Date.now() / 1000).filter((entry) => before === null || Number(entry.at) < Number(before));
  return { entries: all.slice(0, PAGE), more: all.length > PAGE };
}
