// The Audit log tab of the Remote access page (M27.10 part 2): the gateway's two logs
// (`GET /api/remote/audit`, newest first; crates/mulebox-gateway/src/audit_read.rs) said as one
// sentence each: who, what, and allowed or refused with the error code. The pairing log holds
// pairings, revocations, codes, away mode and limits; the requests log every session and request
// from away. Neither holds a key, a code or a payload. Everything the gateway can write has words
// here (remoteAudit.words.test.ts reads its sources). `backticks` mark what is set in mono.

import { dayTime } from "./format";
import { GB } from "./remoteLimits";

export interface AuditEntry {
  at: number; event: string; log?: "pairing" | "requests";
  device?: string | null; fingerprint?: string | null; by?: string | null; detail?: string | null;
  relay?: string | null;  // the relay it is about or came by, by its id (M36.4)
  from?: string | null; op?: string | null; message?: string | null; project?: string | null;
  digest?: string | null; outcome?: "done" | "refused" | "broken" | null; exit?: number | null; error?: string | null;
}
export interface AuditPage { entries: AuditEntry[]; more: boolean }

export type Verdict = "allowed" | "refused" | "noted";
export interface AuditWords { who: string; what: string; verdict: Verdict; says: string }

const WRONG_CODE = new Set(["code_wrong", "locked_out", "code_while_locked", "two_factor_key_wrong"]);

// Whether a line is a refusal: a request refused or broken, a session refused, a wrong code.
export const isRefused = (entry: AuditEntry) =>
  entry.outcome === "refused" || entry.outcome === "broken" || entry.event === "session_refused" || entry.event === "decoy_used" || WRONG_CODE.has(entry.event);

// The time a row shows: with seconds today, with the day before that.
export function auditTime(at: number, now: number): string {
  const time = new Date(at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const said = dayTime(at, now);
  return said.startsWith("today ") ? time : said;
}

const mono = (text: string | null | undefined) => (text ? `\`${text}\`` : "");
const listOf = (detail: string | null | undefined, prefix: string) => {
  const names = (detail ?? "").replace(prefix, "").split(",").map((n) => n.trim()).filter(Boolean);
  return names.length ? names.map(mono).join(", ") : "none";
};
const LIMIT_WORDS: Record<string, string> = {
  sessions: "sessions", uploads: "uploads at once", upload_bytes: "size of one upload", watches: "logs followed", queued_jobs: "jobs waiting",
};
function limitsSaid(detail: string | null | undefined): string {
  try {
    const set = JSON.parse(detail ?? "") as Record<string, number>;
    return Object.entries(set).map(([key, value]) =>
      `${LIMIT_WORDS[key] ?? key} ${key === "upload_bytes" ? `${Math.round((value / GB) * 10) / 10} GB` : value}`).join(", ");
  } catch { return detail ?? ""; }
}
const untilSaid = (detail: string | null | undefined, now: number) => {
  const until = Number(detail);
  return Number.isFinite(until) && until > 0 ? `, until ${dayTime(until, now)}` : "";
};

// What a pairing-log line did, in words.
function pairingWhat(e: AuditEntry, now: number): string {
  const device = mono(e.device);
  switch (e.event) {
    case "pairing_begun": return `Began pairing ${device}`;
    case "paired": return `Paired ${device}${e.detail ? `, ${e.detail}` : ""}`;
    case "revoked": return `Revoked ${device}`;
    case "confirmed": return `Gave a code for ${e.detail ?? "a change"}`;
    case "always_on": return "Turned remote access on, always connected";
    case "away_on": return `Turned away mode on${untilSaid(e.detail, now)}`;
    case "away_off": return "Turned away mode off";
    case "limits_set": return `Set the limits: ${limitsSaid(e.detail)}`;
    case "relay_set": return `Set the relay to ${mono(e.detail)}`;
    case "relay_named": return `Named a relay ${mono(e.detail)}`;
    case "relay_probed": return `Asked whether the relay ${mono(e.detail)} answers`;
    case "decoy_set": return "Took the hash of the decoy token on the relay's VPS";
    case "decoy_seen": return "Saw that the relay's decoy token was used";
    case "decoy_used": return `Turned away somebody who used the decoy token on the relay's VPS${e.detail ? `: ${e.detail}` : ""}`;
    case "relay_token_given": return `Gave ${device} a new token for a relay it uses`;
    case "device_relays": return `Set the relays of ${device}: ${listOf(e.detail, "relays:")}`;
    case "relay_forgotten": return `Removed the relay${e.detail ? ` ${mono(e.detail)}` : ""}`;
    case "projects_set": return `Set the projects ${device} may use from away: ${listOf(e.detail, "projects:")}`;
    case "project_added": return `Added ${listOf(e.detail, "added from away:")} to the projects of ${device}`;
    case "compose_set": return `Set the compose projects of ${device}: ${listOf(e.detail, "compose from away:")}`;
    case "compose_added": return `Allowed compose jobs of ${mono(e.detail)} for ${device}, with a code`;
    case "compose_taken": return `Took compose jobs of ${mono(e.detail)} back from ${device}`;
    case "project_taken": return `Took ${mono(e.detail)} off the projects of ${device}`;
    case "root_made": return "Made the gateway's root certificate";
    case "node_cert_renewed": return `Renewed the certificate of ${device}`;
    case "nodes_on": return "Let in nodes in other places";
    case "nodes_off": return "Stopped letting in nodes in other places";
    case "gateway_cert_renewed": return "Renewed the gateway's certificate";
    case "two_factor_set": return "Set up codes from the authenticator app";
    case "two_factor_offered": return "Made a one-time key for setting up codes on the dashboard";
    case "two_factor_key_wrong": return "Gave a wrong one-time key";
    case "two_factor_reset": return "Reset codes from the authenticator app";
    case "code_wrong": return "Gave a wrong code";
    case "locked_out": return "Gave one wrong code too many: codes are locked for a while";
    case "code_while_locked": return "Gave a code while codes were locked";
    case "upgrade_asked": return `Asked from away to ${e.detail ?? "upgrade a node"}, with a code`;
    default: return `${e.event.replaceAll("_", " ")}${e.detail ? `: ${e.detail}` : ""}`;
  }
}

// A request from away in words: an `rpc` stream by the message it carried, any other stream by
// what it moves (crates/mulebox-gateway/src/allow.rs: a dev machine's and a node's). One not on
// those lists was refused, or is from a newer gateway: it is named as the gateway logged it.
const MESSAGE_WORDS: Record<string, string> = {
  submit: "Sent a job", status: "Read a job's status", watch: "Followed a log", logs: "Read a job's log",
  cancel: "Cancelled a job", job_ok: "Said a long job is fine", take: "Fetched a file a run brought back",
  group: "Read a group of jobs", heartbeat: "Checked in on a job", queue: "Read the queue", history: "Read the history",
  projects: "Read the projects", machines: "Read the machines", asks: "Read the settings history",
  board: "Looked at the dashboard", queue_watch: "Followed the queue from the desktop's icon",
  relays: "Asked which relays it uses",
  permission: "Asked for a permission, or for its answer", remote_read: "Opened its Remote access page", remote_change: "Changed its remote access",
  upgrade: "Asked for or followed an upgrade of a node",
  // A node in another place, about its own jobs.
  claim: "Asked for a job to run", job_update: "Said how a job is going", log_chunk: "Sent part of a job's log",
  steps: "Sent a job's steps", result: "Sent a job's result", taken: "Sent a file a run brings back",
  order_done: "Said a project's cleanup is done", retire: "Read which projects are retired",
};
const OP_WORDS: Record<string, string> = {
  "rpc-upload": "Uploaded a snapshot", "rpc-upload-plan": "Compared files before an upload",
  "rpc-upload-delta": "Uploaded the changes since a snapshot", "rpc-upload-resume": "Uploaded part of a snapshot",
  "rpc-upload-delta-resume": "Uploaded part of the changes", "rpc-download-files": "Fetched a job's files",
  "rpc-download-resume": "Fetched part of a job's files",
  "rpc-download": "Fetched a job to run", "rpc-upload-files": "Sent the files a job kept", renew: "Renewed its certificate",
};
function requestDid(e: AuditEntry): string {
  if (e.message) return MESSAGE_WORDS[e.message] ?? `Sent ${mono(e.message)}`;
  if (!e.op || e.op === "rpc") return "Sent a request";
  return OP_WORDS[e.op] ?? `Opened ${mono(e.op)}`;
}

// What a requests-log line did, in words.
function requestWhat(e: AuditEntry): string {
  if (e.event === "session_open") return `Connected${e.from ? ` from ${mono(e.from)}` : ""}`;
  if (e.event === "session_end") return "Session ended";
  if (e.event === "session_refused") return `Tried to connect${e.from ? ` from ${mono(e.from)}` : ""}`;
  const what = `${requestDid(e)}${e.project ? ` for ${mono(e.project)}` : ""}`;
  return e.digest ? `${what}, snapshot ${mono(e.digest.slice(0, 8))}` : what;
}

function verdictOf(e: AuditEntry): { verdict: Verdict; says: string } {
  const code = mono(e.error);
  if (e.event === "session_end") return { verdict: "noted", says: e.error ? `Ended: ${e.error}` : "Ended" };
  if (e.event === "locked_out" || e.event === "code_while_locked") return { verdict: "refused", says: `Refused (${mono("remote.code_locked")})` };
  if (e.event === "two_factor_key_wrong") return { verdict: "refused", says: `Refused (${mono("remote.setup_key_wrong")})` };
  if (e.event === "code_wrong") return { verdict: "refused", says: `Refused (${mono("remote.code_wrong")})` };
  if (e.event === "decoy_used") return { verdict: "refused", says: "Refused" };
  if (e.event === "session_refused") return { verdict: "refused", says: code ? `Refused (${code})` : "Refused" };
  if (e.outcome === "refused") return { verdict: "refused", says: code ? `Refused (${code})` : "Refused" };
  if (e.outcome === "broken") return { verdict: "refused", says: code ? `Broke off (${code})` : "Broke off" };
  if (e.event === "request" && e.exit) return { verdict: "allowed", says: `Allowed, ended with exit ${e.exit}` };
  return { verdict: "allowed", says: "Allowed" };
}

// Lines whose words name their relay already.
const NAMES_IT = new Set(["relay_set", "relay_named", "relay_probed", "relay_forgotten"]);

// The one sentence of a line: who, what, and the verdict. `relays`: their names by id, where there are several.
export function auditWords(entry: AuditEntry, now: number, relays: Record<string, string> = {}): AuditWords {
  const requests = entry.log === "requests" || entry.event === "request" || entry.event.startsWith("session_");
  const by = entry.by === "home" ? "at home" : entry.by;
  const who = (requests ? entry.device : by ?? entry.device) || "the gateway";
  const relay = entry.relay && !NAMES_IT.has(entry.event) && entry.event !== "request" ? relays[entry.relay] : undefined;
  return { who, what: `${requests ? requestWhat(entry) : pairingWhat(entry, now)}${relay ? `, relay ${mono(relay)}` : ""}`, ...verdictOf(entry) };
}
