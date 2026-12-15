// Smart or standard CI for `npm run dev` (M34.7, dashboard/gate_api.py): the mockup's four
// projects, a node default as suggested, and a switch that answers as the node would.

const now = () => Date.now() / 1000;
type Mode = "smart" | "standard";
type Maker = Record<string, string>;
const DASH: Maker = { person: "the dashboard", machine: "192.168.1.20" };
const AGENT: Maker = { agent: "claude-code", machine: "alice-dev" };
const TERM: Maker = { machine: "alice-dev" };

let node: { mode: Mode; by?: Maker; at?: number } | null = null;
const own: Record<string, { mode: Mode; by: Maker; at: number }> = {
  "docs-site": { mode: "standard", by: AGENT, at: now() - 2 * 86400 },
  "example-api": { mode: "smart", by: TERM, at: now() - 21 * 86400 },
};
const asked: Record<string, { last_asked: number | null; asked_week: number; skipped_week: number }> = {
  "example-app": { last_asked: now() - 3600, asked_week: 31, skipped_week: 14 },
  "docs-site": { last_asked: now() - 3 * 86400, asked_week: 0, skipped_week: 0 },
  "example-api": { last_asked: now() - 7200, asked_week: 19, skipped_week: 6 },
  "example-web": { last_asked: null, asked_week: 0, skipped_week: 0 },
};
const changes: { project: string | null; mode: Mode | null; by: Maker; at: number }[] = [
  { project: "docs-site", mode: "standard", by: AGENT, at: now() - 2 * 86400 },
  { project: null, mode: "smart", by: DASH, at: now() - 6 * 86400 },
  { project: "example-api", mode: "smart", by: TERM, at: now() - 21 * 86400 },
  { project: "example-web", mode: null, by: DASH, at: now() - 22 * 86400 },
  { project: "example-web", mode: "standard", by: AGENT, at: now() - 30 * 86400 },
  { project: null, mode: "standard", by: DASH, at: now() - 31 * 86400 },
];

export function gateBody() {
  const defaultMode: Mode = node?.mode ?? "smart";
  const projects = Object.keys(asked).sort().map((project) => {
    const mine = own[project];
    return { project, mode: mine?.mode ?? defaultMode, from: mine ? "project" : node ? "node default" : "default",
             own: mine ? { ...mine, origin: "owner" } : null, ...asked[project] };
  });
  return { default: { mode: defaultMode, from: node ? "node default" : "default", ...(node ? { by: node.by, at: node.at } : {}) },
           projects, changes, now: now() };
}

export function gateSwitch(said: Record<string, unknown>) {
  const mode = said.mode as Mode | "default";
  if (said.default === true && mode !== "default") node = { mode, by: DASH, at: now() };
  else if (typeof said.project === "string") {
    if (mode === "default") delete own[said.project];
    else own[said.project] = { mode, by: DASH, at: now() };
  }
  changes.unshift({ project: said.default === true ? null : String(said.project), mode: mode === "default" ? null : mode, by: DASH, at: now() });
  return { ok: true };
}
