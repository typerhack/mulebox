// Docker mirrors for `npm run dev` (M16.17, dashboard/mirrors_api.py): the mockup's lists (every
// node's with a mirror, example-app's and web-shop's own) and their changes; a change answers as
// the node would, refusing what common/image_sources.py refuses. MULEBOX_MOCK_SCENE=mirrors-empty
// starts from nothing set: Docker Hub alone, no project list, no change.

const now = () => Date.now() / 1000;
type Maker = Record<string, string>;
interface Change { project: string | null; sources: string[] | null; by: Maker; origin: string; at: number }
const DASH: Maker = { person: "the dashboard", machine: "192.168.1.20" };
const AGENT: Maker = { agent: "Claude Code", machine: "dev-1", from: "example-app" };
const TERM: Maker = { machine: "dev-1", from: "web-shop" };
const empty = process.env.MULEBOX_MOCK_SCENE === "mirrors-empty";

let node: string[] | null = empty ? null : ["docker.io", "mirror.example.com"];
const own: Record<string, string[]> = empty ? {} : {
  "example-app": ["registry.example.net:5000/hub", "docker.io"], "web-shop": ["mirror.example.com"],
};
const changes: Change[] = empty ? [] : [
  { project: null, sources: ["docker.io", "mirror.example.com"], by: DASH, origin: "dashboard", at: now() - 3 * 3600 },
  { project: "example-app", sources: ["registry.example.net:5000/hub", "docker.io"], by: AGENT, origin: "device dev-1", at: now() - 26 * 3600 },
  { project: "web-shop", sources: ["mirror.example.com"], by: TERM, origin: "device dev-1", at: now() - 26.1 * 3600 },
  { project: null, sources: ["mirror.example.com", "docker.io"], by: DASH, origin: "dashboard", at: now() - 50 * 3600 },
];
const KNOWN = ["example-app", "web-shop", "docs-site", "build-tools", "example-api"];

export function mirrorsBody() {
  return { node: node ?? ["docker.io"], node_set: node !== null, projects: { ...own }, known: KNOWN, changes,
           hub: "docker.io", max: 10, max_length: 200, now: now() };
}

// The change, or [status, why] for one the node refuses.
export function mirrorsChange(said: Record<string, unknown>): ReturnType<typeof mirrorsBody> | [number, string] {
  const project = typeof said.project === "string" ? said.project : "";
  const list = said.sources;
  if (list !== null && !(Array.isArray(list) && list.length)) return [400, "send {\"project\": name or \"\", \"sources\": [source, ...] or null}"];
  const sources = list as string[] | null;
  if (sources?.some((s) => s.startsWith("http://"))) return [409, "Docker pulls over https only; give the mirror without http://"];
  if (sources && sources.length > 10) return [409, "at most 10 sources"];
  if (project) {
    if (sources) own[project] = sources;
    else delete own[project];
  } else node = sources;
  changes.unshift({ project: project || null, sources, by: DASH, origin: "dashboard", at: now() });
  return mirrorsBody();
}
