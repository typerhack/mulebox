// Where jobs go for `npm run dev` (M27.11, dashboard/placement_api.py). With one or two nodes all
// are at home; MULEBOX_MOCK_SCENE=where (with MULEBOX_MOCK_MACHINES=4) has build-3 in another place and build-4 a Mac in another
// place. A change that sends more away from home answers that it needs the code; any six digits but
// 000000 pass.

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

export function placementChange(said: Record<string, unknown>, names: string[]): object | [number, string] {
  const code = String(said.code ?? ""), far = Object.keys(FAR).length > 0;
  if (code === "000000") return [409, "that code is not right; give the one your app shows now"];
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
