// The Remote access scenes for `npm run dev` (M27.10), picked with MULEBOX_MOCK_SCENE:
//   remote: away mode on until 9 hours from now, the relay connected; three trusted devices, one
//          whose trust ends in 3 days, and one revoked; two transfers moving through the relay
//          and a device connected with nothing moving; away mode's changes in the settings history.
//   remote-off: away mode off, so the header shows its quiet icon and the route is not dialled.
//   remote-unreachable: away mode on, the relay unreachable with the gateway's last error.
//   remote-always: always connected. remote-lost: the relay went off while it was. remote-new: no relay set.
//   remote-down: off, and the relay does not answer the probe. remote-short: the relay stops before the lock.
//   remote-old: a gateway that cannot be turned on from the dashboard.
//   remote-several, remote-several-lost, remote-plain: dev/relays.ts.
//   remote-none: no gateway on this node (`installed: false`).
// `POST /api/remote/revoke`, `/away-off`, `/limits` and `/projects` change this data as the gateway
// would: a raised limit, an added project or compose turned on needs a code (any six digits but
// 000000, which is a wrong one). `GET /api/remote/audit` pages dev/remoteAudit.ts.
// Every name is an example.

import { job, type MockJob } from "./fixtures.ts";
import { countRoute, relayPost, SEVERAL, withRelays } from "./relays.ts";

const now = () => Date.now() / 1000;
const DAY = 86400, MB = 1e6;
const WHICH = process.env.MULEBOX_MOCK_SCENE ?? "";
export const isRemote = WHICH.startsWith("remote");

type Body = Record<string, any>;  // eslint-disable-line @typescript-eslint/no-explicit-any
const device = (name: string, paired: number, used: number, ends: number, projects: string[], short: string, compose: string[] = []) => ({
  name, short, fingerprint: `SHA256:${short}${"7f3a91c2e0b455d8".repeat(2)}`, projects, compose, paired_at: now() - paired * DAY,
  last_used: now() - used, trust_ends: now() + ends * DAY, state: "trusted", revoked_at: null, revoked_why: null });

const always = ["remote-always", "remote-lost"].includes(WHICH), up = SEVERAL || ["remote", "remote-always", "remote-short", "remote-plain"].includes(WHICH);
const away = up || ["remote-unreachable", "remote-lost", "remote-old"].includes(WHICH);
const state: Body = {
  installed: true, protected: true, sealed: WHICH !== "remote-plain", two_factor: "set",
  devices: [
    device("alice-laptop", 30, 240, 60, ["example-api", "example-app"], "7f3a91c2", ["example-app"]),
    device("alice-desktop", 87, 20, 3, ["example-api"], "c20d4e7b"),
    device("alice-mini", 19, 3 * 3600, 71, [], "05bea3f9"),
    { ...device("alice-old-laptop", 120, 40 * DAY, -10, ["example-app"], "9e11b0c4"), state: "revoked",
      revoked_at: now() - 20 * DAY, revoked_why: "lost on a train" },
  ],
  nodes: [
    { ...device("office-1", 12, 4, 80, ["example-app"], "b81c44de"), online: true, last_seen: now(), slots: 2,
      jobs: [{ job_id: "job-01EXAMPLE00000000000F4A901", project: "example-app", job: "build", started_at: now() - 252, snapshot: null, log: { bytes: 212_000, quiet_s: 1 } }] },
    { ...device("office-2", 9, 3 * 3600, 81, ["example-api"], "44d0aa17"), online: false, last_seen: now() - 3 * 3600, slots: 1, jobs: [] },
  ],
  far: { on: WHICH !== "remote-off", since: now() - 10 * DAY, set_by: "alice-laptop at home" },
  features: WHICH === "remote-old" ? [] : ["remote-page-v1", "always-v1", "relays-v1"],
  away: away ? { on: true, always, since: now() - 9 * DAY, until: always ? null : now() + 9 * 3600, set_by: "alice-laptop at home" } : { on: false, until: null, set_by: null },
  relay: WHICH === "remote-new" ? null : "wss://m.example.com",
  limits: { sessions: 8, uploads: 2, upload_bytes: 2 * 1024 ** 3, watches: 8, queued_jobs: 20 },
  service: {
    running: true, version: "1.153.5", at: now(), connected: up, connected_since: now() - 3 * 3600, relay_until: WHICH === "remote-short" ? now() + 5 * 3600 : null,
    last_error: WHICH === "remote-unreachable" ? "the relay refused the handshake: 502 from m.example.com" : WHICH === "remote-lost" ? "the relay is off, or no longer knows this node" : null,
    last_error_kind: WHICH === "remote-lost" ? "remote.relay_off" : null,
    sessions: WHICH === "remote" ? [{ device: "alice-laptop", since: now() - 600 }, { device: "alice-laptop", since: now() - 200 },
                                    { device: "alice-desktop", since: now() - 900 }, { device: "alice-mini", since: now() - 185 }] : [],
    held: WHICH === "remote" ? [{ device: "alice-laptop", uploads: 1, watches: 2 }, { device: "alice-desktop", uploads: 0, watches: 0 }] : [],
  },
  known: [
    { name: "example-app", last_run: now() - 240, away: { "alice-laptop": now() - 240 } },
    { name: "example-api", last_run: now() - 20, away: { "alice-laptop": now() - DAY, "alice-desktop": now() - 20 } },
    { name: "example-site", last_run: now() - 2 * DAY }, { name: "example-docs", last_run: now() - 9 * DAY },
    ...Array.from({ length: 24 }, (_, i) => ({ name: `example-tool-${i + 1}`, last_run: now() - (20 + i) * DAY })),
  ],
};

function route(): Body | null {
  const counted = countRoute();
  if (counted) return counted;
  if (!state.away.on && !state.far.on) return { state: "off" };
  if (!state.service.connected) return { state: state.service.last_error ? "unreachable" : "connecting", until: state.away.until };
  if (!state.away.on) return { state: "nodes" };
  return { state: "away", until: state.away.until, always: state.away.always, trust_soon: [{ name: "alice-desktop", ends: now() + 3 * DAY, unused: false }] };
}

// The body of `GET /api/remote`; the service's report kept fresh.
export function remoteBody(): Body {
  if (WHICH === "remote-none" || !isRemote) return { installed: false, route: null };
  state.service.at = now();
  return { ...withRelays(state), route: route() };
}
export const remoteRoute = () => (isRemote && WHICH !== "remote-none" ? route() : null);

const needsCode = (code: unknown): Body | null => (
  !code ? { error: "remote.code_needed", message: "this raises exposure: send a code from your user's authenticator app (`--code`)" }
  : code === "000000" ? { error: "remote.code_wrong", message: "that code is wrong; 4 more wrong and codes are locked for 15 minutes" }
  : null);

function limits(said: Body): Body | null {
  const set = said.set as Record<string, number>;
  const raised = Object.entries(set).some(([key, value]) => value > state.limits[key]);
  const refused = raised ? needsCode(said.code) : null;
  if (refused) return refused;
  Object.assign(state.limits, set);
  return null;
}

function projects(said: Body): Body | null {
  const found = [...state.devices, ...state.nodes].find((d: Body) => d.name === said.name && d.state === "trusted");
  if (!found) return { error: "remote.not_paired", message: `no paired device is called "${said.name}"` };
  const key = "compose" in said ? "compose" : "projects", wanted: string[] = said.compose ?? said.set;
  const added = wanted.some((name) => !found[key].includes(name));
  const refused = added ? needsCode(said.code) : null;
  if (refused) return refused;
  found[key] = [...wanted].sort();
  if (key === "projects") found.compose = found.compose.filter((name: string) => wanted.includes(name));
  return null;
}

// Turned on as the gateway does it: a code first, then the lock and the line.
function turnOn(said: Body): Body | null {
  const refused = needsCode(said.code);
  if (refused) return refused;
  if (said.token && said.token.length < 8) return { error: "remote.relay_off", message: `${said.url} refused this token` };
  if (said.url) state.relay = said.url.includes("://") ? said.url : `wss://${said.url}`;
  state.away = { on: true, always: Boolean(said.always), since: now(), until: said.always ? null : now() + said.seconds, set_by: "the owner on the dashboard" };
  Object.assign(state.service, { connected: !said.anyway, connected_since: now(), last_error: null, last_error_kind: null });
  return null;
}

// A POST: null when done, else the gateway's refusal as a 409 body.
export function remotePost(path: string, said: Body): Body | null {
  const one = relayPost(path, said, needsCode);
  if (one !== undefined) return one;
  if (path.endsWith("/probe")) return WHICH === "remote-down" ? { error: "remote.relay_off", message: "the relay is off, or no longer knows this node" } : null;
  if (path.endsWith("/on") || path.endsWith("/relay")) return turnOn(said);
  if (path.endsWith("/limits")) return limits(said);
  if (path.endsWith("/projects")) return projects(said);
  if (path.endsWith("/away-off")) {
    state.away = { on: false, until: null, set_by: null };
    state.service.connected = state.far.on;
    state.service.sessions = [];
    return null;
  }
  if (path.endsWith("/nodes-off")) {
    state.far = { on: false, since: null, set_by: null };
    return null;
  }
  const found = [...state.devices, ...state.nodes].find((d: Body) => d.name === said.name);
  if (!found || found.state !== "trusted") return { error: "remote.no_device", message: `no trusted device named ${said.name}` };
  Object.assign(found, { state: "revoked", revoked_at: now(), revoked_why: "revoked on the dashboard" });
  state.service.sessions = state.service.sessions.filter((s: Body) => s.device !== said.name);
  return null;
}

// Away mode's changes for the settings history (dev/asks.ts).
export const remoteChanges = () => (isRemote ? [
  { id: "chg-away-3", node: null, setting: "away", old: null, new: String(Math.round(now() + 9 * 3600)), how: "away", asked: null,
    by: "alice-laptop at home", at: now() - 3 * 3600, in_force_at: null, undo_of: null },
  { id: "chg-away-2", node: null, setting: "away", old: null, new: "off", how: "away", asked: null,
    by: "the owner on the dashboard", at: now() - 2 * DAY, in_force_at: null, undo_of: null },
  { id: "chg-away-1", node: null, setting: "away", old: null, new: String(Math.round(now() - 2 * DAY)), how: "away", asked: null,
    by: "alice-desktop at home", at: now() - 2 * DAY - 6 * 3600, in_force_at: null, undo_of: null },
] : []);

const sending = (done: number, total: number, more: Body = {}) => ({
  kind: "upload", device: "alice-laptop", bytes: done, total, bytes_s: 1.2 * MB, started_at: now() - 40,
  updated_at: now(), resumes: 0, state: "moving", quiet_s: 0, ...more });

// The `remote` scene's queue: an upload from alice-laptop into line, a fetch by alice-desktop.
export function remoteScene() {
  const running = [job("A41F9C", { state: "running", worker: "build-1", started_at: now() - 134, elapsed_s: 134, usual_s: 240,
                                   section: "running", doing: { stage: "command", cpu_pct: 320 } })];
  const queued: MockJob[] = WHICH !== "remote" ? [] : [
    job("R00001", { state: "uploading", section: "queued", can_run_on: ["build-1"], needs: ["isolated", "walled"],
                    via_relay: "alice-laptop", transfer: sending(41 * MB, 279.6 * MB, { resumes: 1, bytes_s: 96_000 }), branch: "fix/login-form" }),
  ];
  const recent: MockJob[] = WHICH !== "remote" ? [] : [
    job("F1E7C2", { state: "finished", outcome: "passed", shown_state: "passed", worker: "build-1", section: "recent",
                    started_at: now() - 900, finished_at: now() - 600, elapsed_s: 300, duration_s: 300, exit_code: 0,
                    project: "example-api", job: "e2e", via_relay: "alice-desktop",
                    transfer: { ...sending(212.4 * MB, 906.4 * MB), kind: "download", device: "alice-desktop", bytes_s: 614_000 } }),
  ];
  return { running, queued, recent, machines: { "build-1": { slots: 1, state: "busy" } } };
}
