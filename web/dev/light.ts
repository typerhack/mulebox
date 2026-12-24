// The light place for `npm run dev` (M16.18): the moment of docs/design-system/m16/light-place.html
// (two heavy jobs in build-1's slots, a light job 6 minutes in, a quick one beside them, waiting
// rows named light), and what dashboard/light_api.py answers.

import { job } from "./fixtures.ts";

const now = () => Date.now() / 1000;
type Name = { project: string; job: string; kind: string; workflow: string | null };
const RULE = { need: 5, cores: 1, days: 14 };
const entry = (project: string, name: string, code: string, text: string, more: object = {}) =>
  ({ project, job: name, kind: "job", workflow: null, light: code === "light", code, text, runs: 5, need: 5, ...more });
const MB = 2 ** 20;
const ALL = [
  entry("example-app", "guards", "light", "its last 5 runs averaged 0.4 cores at most", { cores: 0.4, memory: 110 * MB, usual_s: 480, held_s: 28200 }),
  entry("example-org__docs-site", "test", "light", "its last 5 runs averaged 0.1 cores at most", { kind: "runner", workflow: "CI", cores: 0.1, memory: 90 * MB, usual_s: 1500, held_s: 40200 }),
  entry("example-app", "smoke", "busy", "one of its last 5 runs averaged 2.3 cores", { cores: 2.3, memory: 900 * MB, usual_s: 360, held_s: 7000 }),
  entry("docs-site", "preview", "unseen", "Docker worked for it out of mulebox's sight (docker build), so what it uses is not known", { usual_s: 420, held_s: 3000 }),
  entry("example-app", "lint-shell", "light", "its last 5 runs averaged 0.3 cores at most", { cores: 0.3, memory: 80 * MB, usual_s: 190, held_s: 11400 }),
  entry("docs-site", "spell", "counting", "3 of the 5 measured runs it needs so far", { runs: 3, cores: 0.5, memory: 140 * MB, usual_s: 130, held_s: 3900 }),
];
const key = (n: Name) => [n.project, n.job, n.kind, n.workflow].join("|");
const said = ({ project, job: name, kind, workflow }: Name): Name => ({ project, job: name, kind, workflow });
let nodes = ["build-1"], named: Name[] = ALL.slice(0, 4).map(said), version = 1;
const changes: object[] = [
  { at: now() - 7200, by: { agent: "Claude Code", machine: "dev-1" }, origin: "device dev-1", on: [], off: [], added: [said(ALL[3])], removed: [] },
  { at: now() - 90000, by: { person: "the dashboard" }, origin: "dashboard", on: ["build-1"], off: [], added: named.slice(0, 3), removed: [] },
];

export function lightBody() {
  const names = new Set(named.map(key));
  return { ...RULE, version: `v${version}`, now: now(), changes,
    nodes: [{ name: "build-1", on: nodes.includes("build-1"), can: true, job_id: null }, { name: "build-2", on: nodes.includes("build-2"), can: true, job_id: null },
            { name: "office-mac", on: false, can: false, job_id: null }],
    jobs: named.map((n) => ALL.find((one) => key(one) === key(n)) ?? { ...entry(n.project, n.job, "counting", "0 of the 5 measured runs it needs so far", { runs: 0 }), ...n }),
    fits: ALL.filter((one) => !names.has(key(one)) && (one.code === "light" || one.code === "counting")) };
}

export function lightChange(given: Record<string, unknown>): ReturnType<typeof lightBody> | [number, string] {
  if (given.base !== `v${version}`) return [409, "the light jobs changed meanwhile; look at them again"];
  const before = named, was = nodes;
  named = (given.jobs as Name[]).map(said);
  nodes = given.nodes as string[];
  version += 1;
  const has = (list: Name[], one: Name) => list.some((n) => key(n) === key(one));
  changes.unshift({ at: now(), by: { person: "the dashboard" }, origin: "dashboard", on: nodes.filter((n) => !was.includes(n)), off: was.filter((n) => !nodes.includes(n)),
                    added: named.filter((n) => !has(before, n)), removed: before.filter((n) => !has(named, n)) });
  return lightBody();
}

export function lightScene() {
  const at = now();
  const run = (id: string, age: number, usual: number, doing: object, more: Record<string, unknown>) =>
    job(id, { state: "running", worker: "build-1", started_at: at - age, elapsed_s: age, usual_s: usual, section: "running",
              doing: { stage: "command", unseen: [], output_at: at - 1, ...doing }, ...more });
  const wait = (id: string, usual: number, more: Record<string, unknown>) =>
    job(id, { section: "queued", can_run_on: ["build-1"], needs: [], usual_s: usual, ...more });
  const light = (code: string, words: string, more: object = {}) => ({ light: { light: code === "light", code, text: words, ...more } });
  const running = [
    run("4F2A00", 250, 540, { cpu_pct: 490, last_line: "tests/test_queue.py ......" }, { branch: "main", job: "test" }),
    run("4F2C00", 160, 300, { cpu_pct: 340, last_line: "transforming (812) src/pages/guide.mdx" }, { project: "docs-site", job: "build", branch: "nav-rework",
        ...light("left", "it left the light place and counts as a slot: it has used more than one core would over its usual length") }),
    run("4F2100", 362, 480, { cpu_pct: 30, peak_memory: 110 * MB, last_line: "ok 212 - refuses a path outside its root" },
        { job: "guards", branch: "fix/path-guards", place: "light", ...light("light", "light: it runs beside the slots and takes none") }),
    run("4F3300", 8, 12, { cpu_pct: 60 }, { project: "docs-site", job: "lint", branch: "nav-rework", place: "quick" }),
  ];
  const queued = [
    wait("4F4000", 660, { job: "e2e", branch: "main" }),
    wait("4F4100", 240, { project: "docs-site", job: "links", branch: "nav-rework", ...light("light", "light: waits for the light place, which 4F2100 has; it takes no slot") }),
    wait("4F4200", 360, { job: "smoke", branch: "fix/path-guards", ...light("busy", "named light, waits for a slot: one of its last 5 runs averaged 2.3 cores") }),
    wait("4F4300", 420, { project: "docs-site", job: "preview", branch: "nav-rework",
                          ...light("unseen", "named light, waits for a slot: Docker worked for it out of mulebox's sight (docker build), so what it uses is not known") }),
  ];
  return { running, queued, machines: {
    "build-1": { slots: 2, state: "busy", more: { quick_place: "busy", light_place: "busy", free_slots: 0 } },
    "build-2": { slots: 2, state: "available", more: { quick_place: "free", light_place: "free" } } } };
}
