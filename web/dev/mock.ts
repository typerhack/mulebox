// A stand-in for the dashboard's API, for `npm run dev` with no dashboard: the routes and
// events of docs/interfaces-m2.md over the made-up data of fixtures.ts. Controls change that
// data and publish it, so menus, arrows, Pause and Cancel can be tried without touching a
// real queue. MULEBOX_MOCK_CONTROLS=off answers as a dashboard whose controls are off.

import type { IncomingMessage, ServerResponse } from "node:http";
import type { Plugin } from "vite";

import { makeScene } from "./scenes.ts";
import { looksTick } from "./looks.ts";
import { quietTick } from "./quiet.ts";
import { relayTick } from "./relay.ts";
import { relayAct, relayBody } from "./relaySwitch.ts";
import { isRemote, remoteBody, remotePost, remoteRoute } from "./remote.ts";
import { remoteAudit } from "./remoteAudit.ts";
import { awayChange, awayRemote, isAway } from "./away.ts";
import { screenAnswer } from "./screens.ts";
import { endsTick } from "./ends.ts";
import { gateBody, gateSwitch } from "./gate.ts";
import { dataOff, freshChange, freshOf } from "./fresh.ts";
import { lightBody, lightChange } from "./light.ts";
import { mirrorsBody, mirrorsChange } from "./mirrors.ts";
import { twoFactorBody, twoFactorPost } from "./twoFactor.ts";
import { barIconBody, barIconPost } from "./barIcon.ts";
import { logoPicked, logoPost } from "./logo.ts";
import { passwordAsk, passwordBody, passwordPost } from "./password.ts";
import { decoysOff, decoysUsed } from "./relays.ts";
import { permissionLive, permissionPost, permissionRead } from "./permission.ts";
import { answerPick, orderAsks, placementBody, placementChange } from "./placement.ts";
import { answerSettings, withSettings } from "./settings.ts";
import { keepMark, removeRead, removeStart, storageBody, sweepStart } from "./storage.ts";
import { answerRetired, retiredNames, withRetired } from "./retired.ts";
import { answerHistory, historyRows } from "./history.ts";
import { TEST_LOGS } from "./tests.ts";
import { asksBody, asksLive, asksPost } from "./asks.ts";
import { changeRules, rulesBody } from "./order.ts";
import { runBody, usageBody } from "./usage.ts";
import { checked } from "./resting.ts";
import { checkedNet, internetFor, setInternet } from "./internet.ts";
import { dropPause, type MockPause } from "./pauses.ts";
import { AGENT_LOG, CI_LOG, CLEAN, VERSION, detail, makeMachines, makeQueue, sample, stats, type MockJob } from "./fixtures.ts";

const CONTROLS = process.env.MULEBOX_MOCK_CONTROLS !== "off";
const TOKEN = "mock-token";
const now = () => Date.now() / 1000;
const scene = makeScene(process.env.MULEBOX_MOCK_SCENE);
const queue: ReturnType<typeof makeQueue> & { pauses?: MockPause[] } = scene?.queue ?? makeQueue();
let machines = makeMachines(queue, scene?.machines);
const viewers = new Set<ServerResponse>();
// A scene with no finished jobs of its own: the History page then shows the default queue's.
// The `tests`, `kinds` and `skipped` scenes' finished jobs are the history as they are, each once.
const history = ["tests", "kinds", "skipped"].includes(process.env.MULEBOX_MOCK_SCENE ?? "") ? queue.recent
  : historyRows(queue.recent.length ? queue.recent : makeQueue().recent, now());
const logOf = (row: MockJob) => TEST_LOGS[row.job_id] ?? (row.kind === "runner" ? CI_LOG : AGENT_LOG);

const send = (res: ServerResponse, event: string, data: unknown, id?: number) =>
  res.write(`${id === undefined ? "" : `id: ${id}\n`}event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
const json = (res: ServerResponse, body: unknown, status = 200) => {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
};
const text = (res: ServerResponse, body: string, status = 200) => {
  res.writeHead(status, { "Content-Type": "text/plain" });
  res.end(`${body}\n`);
};
const sse = (res: ServerResponse) => res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" });

const snapshot = () => ({ now: now(), ...queue });
function panel() {
  const rows = machines.map(withSettings).map((m) => ({ ...m, internet: internetFor(m.name, m.state === "offline"), fresh_data: freshOf(m.name) })), live = rows.filter((m) => m.state !== "offline");
  return { machines: rows, total: rows.length, online: live.length, free_slots: live.reduce((sum, m) => sum + m.free_slots, 0),
           notices: CLEAN ? [] : [{ kind: "client", level: "warning", name: "laptop.local",
                       text: `Dev machine laptop.local runs mulebox 0.0.1, the node ${VERSION}.`, fix: "Upgrade mulebox on it: `pipx upgrade mulebox` (or `uv tool upgrade mulebox` if uv installed it)." },
                     ...machines.filter((m) => m.version !== VERSION).map((m) => ({ kind: "worker", level: "danger", name: m.name,
                       text: `Worker ${m.name} runs mulebox ${m.version}, the coordinator ${VERSION}.`, fix: `Run \`mulebox setup ${m.name}\`.` }))],
           ...asksLive(), ...permissionLive(), decoys_used: decoysUsed(), decoys_off: decoysOff(), order_asks: orderAsks(machines.map((m) => m.name)), password_ask: passwordAsk(), logo: logoPicked(), data_off: dataOff(), route: remoteRoute() };
}
const publish = () => viewers.forEach((res) => { send(res, "queue", snapshot()); send(res, "machines", panel()); });
if (process.env.MULEBOX_MOCK_SCENE === "looks") setInterval(() => { looksTick(queue.running); publish(); }, 2000);
if (process.env.MULEBOX_MOCK_SCENE === "quiet") setInterval(() => { quietTick(queue.running); publish(); }, 2000);
if (process.env.MULEBOX_MOCK_SCENE === "relay" || isRemote) setInterval(() => { relayTick(queue); publish(); }, 2000);
if (process.env.MULEBOX_MOCK_SCENE === "ends") setInterval(() => { endsTick(queue); publish(); }, 4000);
const find = (id: string) => [...queue.running, ...queue.queued, ...queue.recent].find((row) => row.job_id === id);

// A held row's line, for the drag (M33.5): the starts the rows have, given out again in the new
// order, each ending its usual time later. Enough to see starts change while a row moves.
function previewStarts(id: string, place: number) {
  const rows = queue.queued.filter((row) => row.job_id !== id);
  const held = queue.queued.find((row) => row.job_id === id);
  if (held) rows.splice(Math.max(0, Math.min(place - 1, rows.length)), 0, held);
  type Est = { start_at?: number; end_at?: number; [key: string]: unknown };
  const starts = queue.queued.map((row) => (row.estimate as Est | undefined)?.start_at)
    .filter((at): at is number => typeof at === "number").sort((a, b) => a - b);
  const estimates: Record<string, Est> = {};
  let next = 0;
  for (const row of rows) {
    const had = row.estimate as Est | undefined;
    if (!had || typeof had.start_at !== "number") { if (had) estimates[row.job_id] = had; continue; }
    const start = starts[next++];
    const usual = typeof row.usual_s === "number" ? row.usual_s : null;
    estimates[row.job_id] = { ...had, start_at: start, end_at: usual === null ? undefined : start + usual };
  }
  return { estimates };
}

function renumber() {
  queue.queued.forEach((row, index) => { row.position = index + 1; });
}

let taken: MockJob[] = [];  // the jobs the last boost took it from
function controlJob(row: MockJob, action: string): string | null {
  taken = [];
  const at = queue.queued.indexOf(row);
  const to = { first: 0, up: at - 1, down: at + 1, last: queue.queued.length - 1 }[action];
  if (action === "pause") row.paused = true;
  else if (action === "resume") row.paused = false;
  else if (action === "boost") {
    // One running job per machine is boosted: the others there go back to normal (M16.9).
    taken = row.state === "running" ? queue.running.filter((other) => other !== row && other.boost && other.worker === row.worker) : [];
    taken.forEach((other) => { other.boost = false; });
    row.boost = true;
  }
  else if (action === "normal") row.boost = false;
  else if (to !== undefined && at >= 0 && to >= 0 && to < queue.queued.length) {
    queue.queued.splice(at, 1);
    queue.queued.splice(to, 0, row);
    renumber();
  } else return "the job cannot move there";
  return null;
}

function cancel(row: MockJob) {
  for (const list of [queue.running, queue.queued]) {
    const at = list.indexOf(row);
    if (at >= 0) list.splice(at, 1);
  }
  Object.assign(row, { state: "finished", outcome: "cancelled", shown_state: "cancelled", section: "recent",
                       finished_at: now(), position: null, duration_s: row.elapsed_s ?? 0 });
  queue.recent.unshift(row);
  renumber();
  machines = makeMachines(queue, scene?.machines).map((m, index) => ({ ...m,
    state: machines[index].state === "draining" ? "draining" : m.state === "busy" && m.free_slots ? "available" : m.state }));
}

function body(req: IncomingMessage): Promise<Record<string, any>> {  // eslint-disable-line @typescript-eslint/no-explicit-any
  return new Promise((resolve) => {
    let raw = "";
    req.on("data", (chunk) => { raw += chunk; });
    req.on("end", () => { try { resolve(JSON.parse(raw || "{}")); } catch { resolve({}); } });
  });
}

function logStream(res: ServerResponse, row: MockJob) {
  const lines = logOf(row);
  sse(res);
  let offset = 0, sent = 0;
  const push = () => {
    if (sent < lines.length) {
      const data = `${lines[sent]}\n`;
      send(res, "log", { offset, next_offset: offset + data.length, data }, offset + data.length);
      offset += data.length;
      sent += 1;
    } else if (row.state === "finished") {
      send(res, "end", detail(row));
      clearInterval(timer);
      res.end();
    } else res.write("event: beat\ndata: {}\n\n");
  };
  const timer = setInterval(push, row.state === "finished" ? 20 : 700);
  res.on("close", () => clearInterval(timer));
}

async function handle(req: IncomingMessage, res: ServerResponse, next: () => void) {
  const url = new URL(req.url ?? "/", "http://mock");
  const path = url.pathname;
  const post = req.method === "POST";
  if (screenAnswer(url, res, VERSION)) return undefined;
  if (post && !CONTROLS) return text(res, "405: Method Not Allowed", 405);
  if (post && !isAway && req.headers["x-mulebox-token"] !== TOKEN) return text(res, "the page's token is missing or old", 403);
  const jobMatch = /^\/api\/jobs\/([^/]+)(?:\/(.*))?$/.exec(path);
  const machineMatch = /^\/api\/machines\/([^/]+)\/control$/.exec(path);
  if (path === "/api/dev/internet") {   // dev/internet.ts: switch a node's state while the page is open
    setInternet(url.searchParams.entries());
    publish();
    return json(res, { ok: true });
  }
  if (path === "/healthz") return json(res, { ok: true, version: VERSION, lan: false, sign_in: false });
  if (path === "/api/session") return json(res, { action_token: CONTROLS && !isAway ? TOKEN : null, cancel_token: null });
  if (path === "/api/gate") {
    if (post) return void body(req).then((said) => json(res, gateSwitch(said)));
    return json(res, gateBody());
  }
  if (path === "/api/light") {
    const answer = post ? lightChange(await body(req)) : lightBody();
    return Array.isArray(answer) ? text(res, answer[1], answer[0]) : json(res, answer);
  }
  if (path === "/api/fresh-data" && post) {
    const answer = freshChange(await body(req) as Record<string, string>, publish);
    return Array.isArray(answer) ? text(res, answer[1], answer[0]) : json(res, answer);
  }
  if (path === "/api/mirrors") {
    if (!post) return json(res, mirrorsBody());
    const answer = mirrorsChange(await body(req));
    return Array.isArray(answer) ? text(res, answer[1], answer[0]) : json(res, answer);
  }
  if (path === "/api/placement") {
    if (!post) return json(res, placementBody(machines.map((m) => m.name)));
    const answer = placementChange(await body(req), machines.map((m) => m.name));
    return Array.isArray(answer) ? text(res, answer[1], answer[0]) : json(res, answer);
  }
  if (path === "/api/queue/preview") return json(res, previewStarts(url.searchParams.get("job") ?? "", Number(url.searchParams.get("place"))));
  if (path === "/api/queue/rules") {
    if (!post) return json(res, { ...rulesBody(), retired: retiredNames() });
    const refusal = changeRules(await body(req));
    return refusal ? text(res, refusal, 409) : json(res, { ...rulesBody(), retired: retiredNames() });
  }
  if (path === "/api/asks") {
    const editable = CONTROLS, history = Number(url.searchParams.get("history") ?? 50);
    if (!post) return json(res, asksBody(editable, history));
    const answer = asksPost(await body(req), `the dashboard, from ${req.socket.remoteAddress ?? "an unknown address"}`);
    if (Array.isArray(answer)) return text(res, answer[1], answer[0]);
    publish();
    return json(res, { ...asksBody(editable, history), ...answer });
  }
  if (path.startsWith("/api/two-factor")) {
    if (!post) return json(res, twoFactorBody(CONTROLS));
    const [status, answer] = twoFactorPost(path, await body(req));
    return json(res, answer, status);
  }
  if (path === "/api/bar-icon") {
    if (!post) return json(res, barIconBody(CONTROLS));
    const answer = await barIconPost(await body(req));
    return typeof answer === "string" ? text(res, answer, 409) : json(res, answer);
  }
  if (path === "/api/logo" && post) {
    const answer = logoPost(await body(req));
    if (typeof answer === "string") return text(res, answer, 409);
    publish();
    return json(res, answer);
  }
  if (path.startsWith("/api/password")) {
    if (!post) return json(res, passwordBody(CONTROLS));
    const [status, answer] = passwordPost(path, await body(req));
    publish();
    return json(res, answer, status);
  }
  if (isAway && path === "/api/relay") {
    const refused = post ? relayAct(await body(req)) : null;
    return refused ? json(res, refused, 409) : json(res, post ? { on: true } : relayBody());
  }
  if (path.startsWith("/api/permission")) {
    if (!post) {
      const ask = permissionRead(url.searchParams.get("id"));
      return ask ? json(res, ask) : text(res, "there is no such question", 404);
    }
    const [status, answer] = permissionPost(path, await body(req));
    publish();
    return json(res, answer, status);
  }
  if (isAway && path.startsWith("/api/remote")) {
    const said = post ? awayChange(await body(req)) : awayRemote();
    return json(res, said, said.error ? 409 : 200);
  }
  if (path === "/api/remote") return json(res, remoteBody());
  if (path === "/api/remote/audit") return json(res, remoteAudit(url.searchParams.get("before")));
  if (["/api/remote/probe", "/api/remote/on", "/api/remote/relay", "/api/remote/relay-name", "/api/remote/relay-remove", "/api/remote/decoy", "/api/remote/decoy-seen", "/api/remote/device-relays", "/api/remote/revoke", "/api/remote/away-off", "/api/remote/nodes-off", "/api/remote/limits", "/api/remote/projects"].includes(path)) {
    if (!post) return text(res, "405: Method Not Allowed", 405);
    const refused = remotePost(path, await body(req));
    if (refused) return json(res, refused, 409);
    publish();
    return json(res, { ok: true });
  }
  if (path === "/api/queue") return json(res, snapshot());
  if (path === "/api/machines") return json(res, panel());
  if (path === "/api/storage") return json(res, { ...storageBody(machines, CONTROLS), retired: retiredNames() });
  if (path.startsWith("/api/retired")) {
    const answer = answerRetired(path, url.searchParams, post ? await body(req) : null, machines, storageBody(machines, CONTROLS).nodes,
      [...queue.running, ...queue.queued].map((row) => String(row.project)), CONTROLS);
    return Array.isArray(answer) ? text(res, answer[1], answer[0]) : json(res, answer);
  }
  if (path === "/api/storage/keep" && post) return json(res, keepMark(await body(req)));
  if (path === "/api/storage/remove" && post) return json(res, removeStart(await body(req), machines.filter((m) => m.state !== "offline").map((m) => m.name)));
  if (path === "/api/storage/sweep" && post) return json(res, sweepStart(await body(req)));
  if (path.startsWith("/api/storage/remove/")) return json(res, removeRead(path.slice(20)) ?? { done: true, answers: [] });
  if (path === "/api/history") {
    const { status, body } = withRetired(answerHistory(history, url.searchParams));
    await new Promise((done) => setTimeout(done, 100 + Math.random() * 400));
    return status === 200 ? json(res, body) : text(res, String(body), status);
  }
  if (path === "/api/stats") return json(res, stats((url.searchParams.get("day_starts") ?? "").split(",").filter(Boolean).map(Number)));
  if (path === "/api/usage") return json(res, usageBody(machines.map((m) => m.name), url.searchParams));
  if (path.startsWith("/api/usage/")) {
    const row = find(decodeURIComponent(path.slice(11)));
    return row ? json(res, runBody(machines.map((m) => m.name), row)) : text(res, "no such job", 404);
  }
  if (path === "/api/metrics") {
    const name = url.searchParams.get("machine"), row = machines.find((m) => m.name === name);
    if (name && !row) return text(res, "no such machine", 404);
    const live = !row || row.state !== "offline";
    const history = live ? Array.from({ length: 150 }, (_, i) => sample(now() - 2 * (149 - i), machines.indexOf(row ?? machines[0]))) : [];
    return json(res, { machine: row?.name ?? machines[0].name, host: !row || row.host, last_seen: row?.last_seen ?? now(), history });
  }
  if (path === "/api/events") {
    sse(res);
    viewers.add(res);
    send(res, "queue", snapshot());
    send(res, "machines", panel());
    send(res, "metrics_history", { history: Array.from({ length: 150 }, (_, i) => sample(now() - 2 * (149 - i))) });
    const timer = setInterval(() => send(res, "metrics", sample(now())), 2000);
    res.on("close", () => { clearInterval(timer); viewers.delete(res); });
    return undefined;
  }
  const settingsMatch = /^\/api\/machines\/([^/]+)\/settings$/.exec(path);
  if (settingsMatch) {
    const row = machines.find((m) => m.name === decodeURIComponent(settingsMatch[1]));
    if (!row) return text(res, "no such machine", 404);
    if (post && !CONTROLS) return text(res, "405: Method Not Allowed", 405);
    const { status, body: answer } = answerSettings(row, post ? await body(req) : null, CONTROLS, publish);
    if (post) publish();
    return typeof answer === "string" ? text(res, answer, status) : json(res, answer, status);
  }
  if (machineMatch && post) {
    const row = machines.find((m) => m.name === decodeURIComponent(machineMatch[1]));
    const { action } = await body(req);
    if (!row) return text(res, "no such machine", 404);
    if (action === "check") setTimeout(() => { checked(row); checkedNet(row.name); publish(); }, 1500);
    else if (action === "check-internet") setTimeout(() => { checkedNet(row.name, true); publish(); }, 1500);
    else await new Promise((done) => { setTimeout(done, 2500); });  // a busy node on a slow line
    if (action === "pause" || action === "resume") row.state = action === "pause" ? "draining" : row.free_slots ? "available" : "busy";
    if (action === "resume") dropPause(queue.pauses, "machine", row.name);
    publish();
    return json(res, { machine: row.name, action, running: row.jobs.length });
  }
  if (jobMatch) {
    const row = find(decodeURIComponent(jobMatch[1]));
    if (!row) return text(res, "no such job", 404);
    if (!jobMatch[2]) return json(res, { ...detail(row), project_retired: retiredNames().includes(String(row.project)) });
    if (jobMatch[2] === "log.txt") return text(res, logOf(row).join("\n"));
    if (jobMatch[2] === "log") return logStream(res, row);
    if (jobMatch[2] === "files.tar.gz") {
      if (!(row.files_pack as { bytes?: number } | undefined)?.bytes) return text(res, "this job has no kept files here", 404);
      res.writeHead(200, { "Content-Type": "application/gzip", "Content-Disposition": `attachment; filename="mulebox-files-${row.job_id}.tar.gz"` });
      return res.end("a stand-in for the job's pack\n");
    }
    if (post && row.state === "finished") return text(res, "the job has finished", 409);
    if (post && jobMatch[2] === "release") {
      if (row.kind !== "hold") return text(res, `job ${row.job_id} is not a hold; \`mulebox cancel\` stops a job`, 409);
      const held = row.state === "running";
      dropPause(queue.pauses, "hold", row.job_id);
      cancel(row);
      Object.assign(row, held ? { outcome: "passed", shown_state: "passed" } : {});
      publish();
      return json(res, { job_id: row.job_id, state: "finished", outcome: row.outcome, node: row.pinned_worker });
    }
    if (post && jobMatch[2] === "cancel") {
      cancel(row);
      publish();
      return json(res, { job_id: row.job_id, state: "finished", outcome: "cancelled", cancel_requested: true });
    }
    if (post && jobMatch[2] === "node") {
      const refusal = answerPick(row, await body(req));
      if (refusal) return text(res, refusal, 409);
      publish();
      return json(res, { job_id: row.job_id, pick: row.pick });
    }
    if (post && jobMatch[2] === "control") {
      const { action } = await body(req);
      const refusal = controlJob(row, action);
      if (refusal) return text(res, refusal, 409);
      if (action === "resume") dropPause(queue.pauses, "job", row.job_id);
      publish();
      return json(res, { job_id: row.job_id, action, state: row.state, position: row.position, paused: row.paused, boost: row.boost,
                         ...(taken.length ? { boost_taken_from: taken.map((other) => other.job_id) } : {}) });
    }
  }
  return next();
}

export function mockApi(): Plugin {
  return {
    name: "mulebox-mock-api",
    configureServer(server) {
      // a node reports a new round of its internet check every 30 s (dev/internet.ts); started here,
      // not as the file loads, as `vite build` loads it too and would never exit
      setInterval(publish, 30_000);
      server.middlewares.use((req, res, next) => {
        if (req.url?.startsWith("/api/") || req.url?.startsWith("/healthz")) void handle(req, res, next);
        else next();
      });
    },
  };
}
