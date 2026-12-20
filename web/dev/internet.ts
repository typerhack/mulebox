// Whether the nodes reach the internet, for `npm run dev` (M33.16). Every online node reaches it
// unless told otherwise: MULEBOX_MOCK_INTERNET="build-1=out,build-3=partly" at the start, or
// while the server runs, a request to /api/dev/internet?build-1=out (ok, out, partly, stale: its
// report 6 min old, old: a worker too old to say). Check now answers after a moment with a new
// round, as a real node does. Each state keeps the time it began, so "since 10:42" holds still
// and a return says how long it was out.

const now = () => Date.now() / 1000;
const HOSTS: [string, string, number][] = [["registry-1.docker.io", "docker-hub", 84], ["pypi.org", "pypi", 41],
                                           ["registry.npmjs.org", "npm", 38], ["github.com", "github", 52]];
type Spec = "ok" | "out" | "partly" | "stale" | "old";
const SPECS: Spec[] = ["ok", "out", "partly", "stale", "old"];

const specs = new Map<string, { spec: Spec; since: number }>();
const rounds = new Map<string, { round: number; at: number; answers: number }>();
const BOOT = now();

export function setInternet(pairs: Iterable<[string, string]>) {
  for (const [name, value] of pairs) {
    const spec = SPECS.includes(value as Spec) ? (value as Spec) : "ok";
    // a state already out keeps its start; one that just began starts now (14 min back at launch)
    const had = specs.get(name);
    specs.set(name, { spec, since: had?.spec === spec ? had.since : had ? now() : now() - 14 * 60 });
  }
}
setInternet((process.env.MULEBOX_MOCK_INTERNET ?? "").split(",").filter(Boolean).map((pair) => pair.split("=") as [string, string]));

export function checkedNet(name: string, asked = false) {
  const had = rounds.get(name) ?? { round: 40, at: now() - 12, answers: 0 };
  rounds.set(name, { round: had.round + 1, at: now(), answers: had.answers + Number(asked) });
}

export function internetFor(name: string, offline: boolean) {
  const { spec, since } = specs.get(name) ?? { spec: "ok" as Spec, since: now() - 3 * 3600 };
  if (offline || spec === "old") return null;
  const stale = spec === "stale";
  const { round, at, answers } = rounds.get(name) ?? { round: 40, at: now() - 12, answers: 0 };
  const checkedAt = stale ? now() - 6 * 60 : Math.max(at, now() - 30 + ((now() - at) % 30));
  const hosts = HOSTS.map(([host, use, ms], index) => {
    const down = spec === "out" || (spec === "partly" && index === 0);
    return { host, use, ok: !down, ms: down ? null : ms, error: down ? "no answer" : null, since: down || spec === "ok" ? since : since - 3600 };
  });
  const state = stale ? "unknown" : spec === "out" ? "out" : spec === "partly" ? "partly" : "connected";
  return { state, since: stale ? since - 3600 : since, checked_at: checkedAt, round, answers, boot: BOOT, every_s: 30, hosts,
           stale, ...(stale ? { said: "connected" } : {}) };
}
