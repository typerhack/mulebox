// Where jobs go for `npm run dev` (M27.11, dashboard/placement_api.py). With one or two nodes all
// are at home; MULEBOX_MOCK_SCENE=where (with MULEBOX_MOCK_MACHINES=4) has build-3 in another place and build-4 a Mac in another
// place. A change that sends more away from home answers that it needs the code; any six digits but
// 000000 pass.

import { job, type MockJob } from "./fixtures.ts";

type Step = { node: string; far: boolean; wait_s: number; online: boolean; projects?: string[] };
const FAR: Record<string, string[]> = process.env.MULEBOX_MOCK_SCENE === "where" ? { "build-3": ["example-app", "shop"], "build-4": ["example-app"] } : {};
const MAC = "build-4";
const order: Record<string, { node: string; wait_s: number }[]> = {};
let agents = { level: "allow", never: [] as string[] };
const WEEK = { "example-app": { jobs: 61, on: { "build-1": 40, "build-2": 19, "build-3": 2 } }, shop: { jobs: 38, on: { "build-1": 38 } } };

function stepsOf(system: string, names: string[]): Step[] {
  const mine = names.filter((name) => (name === MAC && MAC in FAR) === (system === "macos"));
  const kept = order[system] ?? mine.map((node) => ({ node, wait_s: node in FAR ? 300 : 30 }));
  return kept.map(({ node, wait_s }) => ({ node, wait_s, far: node in FAR, online: true, ...(node in FAR ? { projects: FAR[node] } : {}) }));
}

export function placementBody(names: string[]) {
  const systems = Object.fromEntries(["linux", "macos"].map((system) => [system, { chosen: system in order, steps: stepsOf(system, names) }])
    .filter(([, found]) => (found as { steps: Step[] }).steps.length));
  return { systems, agents, week: Object.keys(FAR).length ? WEEK : {}, features: [] };
}

// One suggestion that waits, for a shorter wait before the node in another place.
let suggestedAt: number | null = Date.now() / 1000 - 900;
export function orderAsks(names: string[]) {
  if (!FAR["build-3"] || suggestedAt === null) return [];
  const steps = stepsOf("linux", names).map(({ node, wait_s, far }) => ({ node, wait_s, far }));
  return [{ system: "linux", now: steps, steps: steps.map((step) => (step.far ? { ...step, wait_s: 60 } : step)), at: suggestedAt, code: true,
            by: { ...AGENT, from: "shop" }, why: "shop's gate waited over 4 minutes behind home's slots 14 times this week, and runs in 3 minutes on build-3" }];
}

export function placementChange(said: Record<string, unknown>, names: string[]): object | [number, string] {
  const code = String(said.code ?? ""), far = Object.keys(FAR).length > 0;
  if (code === "000000") return [409, "that code is not right; give the one your app shows now"];
  if (said.answer) {
    if (suggestedAt !== said.at) return [409, "no suggestion for linux jobs waits for an answer"];
    if (said.answer === "approve") {
      if (!code) return { code_needed: "sending more linux jobs to build-3 needs your user's 2FA code, as more source would leave home" };
      order.linux = orderAsks(names)[0].steps.map(({ node, wait_s }) => ({ node, wait_s }));
    }
    suggestedAt = null;
    return placementBody(names);
  }
  if (said.agents) {
    const next = said.agents as typeof agents, levels = ["never", "ask", "allow"];
    const looser = levels.indexOf(next.level) > levels.indexOf(agents.level) || agents.never.some((name) => !next.never.includes(name));
    if (far && looser && !code) return { code_needed: "letting agents pick more nodes needs your user's 2FA code, as more source would leave home" };
    agents = next;
    return placementBody(names);
  }
  const system = String(said.system), steps = said.steps as { node: string; wait_s: number }[] | null;
  const old = stepsOf(system, names);
  const next = steps ?? names.filter((n) => old.some((o) => o.node === n)).map((node) => ({ node, wait_s: node in FAR ? 300 : 30 }));
  const more = next.some((step, at) => step.node in FAR && (at < old.findIndex((o) => o.node === step.node) || step.wait_s < old.find((o) => o.node === step.node)!.wait_s));
  if (more && !code) return { code_needed: `sending more ${system} jobs away needs your user's 2FA code, as more source would leave home` };
  if (steps) order[system] = steps;
  else delete order[system];
  return placementBody(names);
}

// Why each job went to its node, and agents' picks: in force, for the owner to answer, declined.
const AGENT = { agent: "Claude Code", session: "7f3a91c2", machine: "dev-1" };
export function whereScene() {
  const at = Date.now() / 1000;
  const pick = (node: string, why: string, more = {}) => ({ node, only: false, state: "in_force", why, by: AGENT, at: at - 40, ...more });
  const run = (id: string, worker: string, age: number, more: Record<string, unknown>) => job(id, { state: "running", section: "running", worker,
    started_at: at - age, elapsed_s: age, usual_s: 200, doing: { stage: "command", cpu_pct: 210 }, ...more });
  const wait = (id: string, more: Record<string, unknown>) => job(id, { section: "queued", can_run_on: ["build-1", "build-2", "build-3"], needs: [], ...more });
  const running = [
    run("A41F9C", "build-1", 134, { branch: "feature/login", placed: { node: "build-1", why: "the first in the order of nodes" } }),
    run("E93B21", "build-3", 72, { project: "shop", branch: "main", placed: { node: "build-3", why: "no node before it could start it within 5m" } }),
    run("C07E55", "build-4", 41, { branch: "fix-safari-menu", pick: pick("build-4", "needs Safari 18", { only: true }) }),
    run("B0E6F5", "build-2", 243, { project: "docs-site", branch: "draft", placed: { node: "build-2", why: "no other node can run it now" } }),
  ];
  const queued = [
    wait("W00001", { project: "shop", branch: "fix/totals", pick: pick("build-3", "home's slots are full and it runs in 3 minutes there", { state: "waiting" }) }),
    wait("W00002", { branch: "cart-totals", pick: pick("build-1", "the branch is set up there", { only: true }), can_run_on: ["build-1"], pinned_worker: "build-1" }),
    wait("W00003", { project: "docs-site", branch: "main", pick: pick("build-2", "", { by: { person: "alice", machine: "dev-1" } }) }),
  ];
  return { running, queued, machines: { "build-1": { slots: 2, state: "busy" }, "build-2": { slots: 1, state: "busy" },
                                        "build-3": { slots: 2, state: "busy" }, "build-4": { slots: 2, state: "busy" } } };
}

export function answerPick(row: MockJob, said: Record<string, unknown>): string | null {
  const had = row.pick as { state: string; at: number } | undefined;
  if (had?.state !== "waiting") return `job ${row.job_id} has no pick that waits for an answer`;
  if (had.at !== said.at) return `another node was picked for job ${row.job_id} since; look at it again`;
  row.pick = { ...had, state: said.answer === "approve" ? "in_force" : "declined" };
  return null;
}
