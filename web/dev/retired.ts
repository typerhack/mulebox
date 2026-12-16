// Retired projects for the stand-in API (M33.4; the server: mulebox/dashboard/retired_api.py):
// `GET /api/retired`, a preview of what retiring a project would free, and retire, bring back,
// keep it and the rule that retires by itself. With MULEBOX_MOCK_SCENE=retired it starts with
// four retirements: one by mulebox itself, one by an agent with a node pending and one on an older
// mulebox, one from the dashboard, and one brought back by a job; the rule is on at 30 days with
// example-shop due in two days (example-docs, due in one, has kept files: the rule skips it until
// "Include projects with kept files" is on). Otherwise it starts with none. A retirement made here is done on
// each online node after three seconds; an offline node stays pending.

const GB = 1e9, DAY = 86400;
const now = () => Date.now() / 1000;
const SCENE = process.env.MULEBOX_MOCK_SCENE === "retired";

interface Part { node: string; state: string; freed: number | null; at: number | null; error: string | null; due?: number }
interface Mock {
  id: number; project: string; why: string | null; by: Record<string, string> | null; origin: string; at: number;
  ended_at: number | null; ended_how: string | null; ended_job: string | null; ended_origin: string | null;
  jobs: number; kept_files: { jobs: number; bytes: number }; snapshot_bytes: number; nodes: Part[];
}
const done = (node: string, gb: number, at: number): Part => ({ node, state: "done", freed: gb * GB, at, error: null });
const made = (id: number, project: string, more: Partial<Mock>): Mock => ({
  id, project, why: null, by: null, origin: "dashboard", at: now() - DAY, ended_at: null, ended_how: null, ended_job: null,
  ended_origin: null, jobs: 12, kept_files: { jobs: 0, bytes: 0 }, snapshot_bytes: 0, nodes: [], ...more });

const list: Mock[] = SCENE ? [
  made(5, "example-web", { why: "drill for the compose trial, done", by: { agent: "Claude Code", machine: "alice-dev", session: "s-41" },
    origin: "device alice-dev", at: now() - 3 * 3600, jobs: 40, snapshot_bytes: 0.04 * GB,
    nodes: [done("build-1", 0.9, now() - 3 * 3600), { node: "build-2", state: "pending", freed: null, at: null, error: null },
            { node: "build-3", state: "unsupported", freed: null, at: null, error: null }] }),
  made(4, "example-poc", { why: "No job for 30 days", origin: "auto", at: now() - 2 * DAY, jobs: 212,
    kept_files: { jobs: 2, bytes: 0.1 * GB }, snapshot_bytes: 0.2 * GB, nodes: [done("build-1", 3.4, now() - 2 * DAY), done("build-3", 0.4, now() - 2 * DAY)] }),
  made(3, "example-legacy", { why: "replaced by example-app", at: now() - 26 * DAY, jobs: 418,
    kept_files: { jobs: 3, bytes: 0.3 * GB }, nodes: [done("build-1", 5.9, now() - 26 * DAY)] }),
  made(2, "demo-site", { origin: "owner", by: { machine: "alice-dev" }, at: now() - 75 * DAY, jobs: 57,
    ended_at: now() - 40 * DAY, ended_how: "job", ended_job: "job-01EXAMPLED00031", ended_origin: "device alice-dev",
    nodes: [done("build-1", 1.3, now() - 75 * DAY)] }),
] : [];
let auto = { days: SCENE ? 30 : 0, include_kept: false, warn_days: 3, keeps: {} as Record<string, number> };

// What each project's preview holds, beside what the storage report says.
const KEPT: Record<string, { jobs: number; bytes: number }> = { "example-docs": { jobs: 2, bytes: 0.12 * GB } };

const settle = (r: Mock) => r.nodes.forEach((part) => {
  if (part.state === "running" && part.due && now() >= part.due) Object.assign(part, { state: "done", at: now() });
});
const shown = (r: Mock) => {
  settle(r);
  const { nodes, ...rest } = r;
  const parts = nodes.map(({ due: _due, ...part }) => part);  // eslint-disable-line @typescript-eslint/no-unused-vars
  return { ...rest, nodes: parts, freed: parts.reduce((sum, p) => sum + (p.state === "done" ? p.freed ?? 0 : 0), 0)
    + (rest.kept_files.bytes + rest.snapshot_bytes) };
};
export const retiredNames = () => list.filter((r) => r.ended_at === null).map((r) => r.project);

function autoBody() {
  // As the node lists them (coordinator/retire_auto.py): due within the warning's days, and never
  // a project with kept files while the rule leaves those out.
  const next = !auto.days ? [] : [
    { project: "example-shop", last_job_at: now() - (auto.days - 2) * DAY, kept_files: 0 },
    { project: "example-docs", last_job_at: now() - (auto.days - 1) * DAY, kept_files: 2 },
  ].filter((n) => !retiredNames().includes(n.project) && (auto.include_kept || !n.kept_files)).map((n) => {
    const from = Math.max(n.last_job_at, auto.keeps[n.project] ?? 0), due = from + auto.days * DAY;
    return { ...n, due_at: due, warned: true };
  }).filter((n) => n.due_at - now() <= auto.warn_days * DAY).sort((a, b) => a.due_at - b.due_at);
  return { days: auto.days, include_kept: auto.include_kept, warn_days: auto.warn_days, next };
}

export function retiredBody(editable: boolean) {
  return { editable, retired: retiredNames(), retirements: [...list].sort((a, b) => b.at - a.at).map(shown), auto: autoBody(), next_before: null,
    totals: { retirements: list.length, in_force: retiredNames().length, freed: list.map(shown).reduce((sum, r) => sum + r.freed, 0) } };
}

interface Seen { name: string; state: string }
type Sizes = Record<string, Record<string, { home: number; caches: number; folders: number; size: number }>>;
export function retiredPreview(project: string, machines: Seen[], sizes: Sizes, busy: string[]) {
  const nodes = machines.map((m) => {
    const held = sizes[m.name]?.[project];
    return { node: m.name, online: m.state !== "offline", supported: m.name !== "build-3",
             bytes: held ? held.size : 0, folders: held?.folders ?? 0, caches: held?.caches ?? 0 };
  }).filter((n) => n.bytes || n.folders);
  const kept = KEPT[project] ?? { jobs: 0, bytes: 0 };
  const snapshot = 0.05 * GB;
  return {
    project, nodes, snapshot_bytes: snapshot, kept_files: kept, jobs: 30 + project.length,
    total_bytes: nodes.reduce((sum, n) => sum + (n.supported ? n.bytes ?? 0 : 0), 0) + snapshot + kept.bytes,
    stays: { images: true, shared: ["browsers", "toolchains"] },
    blockers: busy.includes(project) ? [`a job of ${project} is in the line or running; retire it once it ends`] : [],
  };
}

export function retire(body: Record<string, unknown>, machines: Seen[], busy: string[], origin = "dashboard"): [number, string] | object {
  const project = String(body.project ?? "");
  if (!project) return [400, "send {\"project\": ...}"];
  if (retiredNames().includes(project)) return [409, `${project} is retired already`];
  if (busy.includes(project)) return [409, `${project} cannot be retired now: a job of it is in the line or running`];
  const r = made(Math.max(0, ...list.map((x) => x.id)) + 1, project, {
    why: typeof body.reason === "string" ? body.reason : null, origin, at: now(), jobs: 30 + project.length,
    kept_files: KEPT[project] ?? { jobs: 0, bytes: 0 }, snapshot_bytes: 0.05 * GB,
    nodes: machines.map((m) => (m.name === "build-3" ? { node: m.name, state: "unsupported", freed: null, at: null, error: null }
      : m.state === "offline" ? { node: m.name, state: "pending", freed: null, at: null, error: null }
      : { node: m.name, state: "running", freed: 1.2 * GB, at: null, error: null, due: now() + 3 })),
  });
  list.unshift(r);
  return { retirement: shown(r) };
}

export function bringBack(body: Record<string, unknown>): [number, string] | object {
  const r = list.find((x) => x.project === body.project && x.ended_at === null);
  if (!r) return [409, `${String(body.project)} is not retired`];
  Object.assign(r, { ended_at: now(), ended_how: "hand", ended_origin: "dashboard" });
  r.nodes.forEach((part) => { if (part.state === "pending") part.state = "cancelled"; });
  return { retirement: shown(r) };
}

export function keepHere(body: Record<string, unknown>) {
  auto.keeps[String(body.project)] = now();
  return { auto: autoBody() };
}

export function setAuto(body: Record<string, unknown>): [number, string] | object {
  const days = Number(body.days);
  if (![0, 15, 30, 60].includes(days)) return [400, "days must be 0, 15, 30 or 60"];
  auto = { ...auto, days, include_kept: body.include_kept === true };
  return { auto: autoBody() };
}

// Each node's projects as the storage report has them, for a preview.
interface Held { project: string; home: number; caches: number; folders: { size: number }[] }
export const sizesOf = (nodes: { node: string; report: unknown }[]): Sizes => Object.fromEntries(nodes.map((node) => [node.node,
  Object.fromEntries(((node.report as { projects?: Held[] } | null)?.projects ?? []).map((p) => [p.project,
    { home: p.home, caches: p.caches, folders: p.folders.length, size: p.home + p.caches + p.folders.reduce((sum, f) => sum + f.size, 0) }]))]));

// History's rows say when their project is retired; its picker leaves retired projects out.
export function withRetired(answer: { status: number; body: unknown }) {
  if (answer.status !== 200) return answer;
  const gone = retiredNames(), page = answer.body as { jobs: { project?: unknown }[]; choices?: Record<string, string[]> };
  return { status: 200, body: { ...page, jobs: page.jobs.map((row) => ({ ...row, retired: gone.includes(String(row.project)) })),
    ...(page.choices ? { choices: { ...page.choices, project: page.choices.project.filter((name) => !gone.includes(name)) } } : {}) } };
}

// The routes: `said` is a POST's body, null for a read. `busy`: projects with a job in line or
// running, which cannot be retired.
export function answerRetired(path: string, query: URLSearchParams, said: Record<string, unknown> | null, machines: Seen[],
                              nodes: { node: string; report: unknown }[], busy: string[], editable: boolean): [number, string] | object {
  const seen = machines.map((m) => ({ name: m.name, state: m.state }));
  if (said === null) {
    if (path === "/api/retired") return retiredBody(editable);
    if (path === "/api/retired/preview") return retiredPreview(query.get("project") ?? "", seen, sizesOf(nodes), busy);
    return [404, "not found"];
  }
  if (path === "/api/retired/retire") return retire(said, seen, busy);
  if (path === "/api/retired/back") return bringBack(said);
  if (path === "/api/retired/keep") return keepHere(said);
  if (path === "/api/retired/auto") return setAuto(said);
  return [404, "not found"];
}
