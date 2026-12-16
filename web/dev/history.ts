// The stand-in for `GET /api/history` (docs/interfaces-m2.md): the made-up finished jobs,
// repeated into enough rows to page through, with the same filters, kinds, period, counts,
// search and 400s as the real route (mulebox/coordinator/history_query.py). It answers after a
// short random wait, so a superseded request can come back late, as it can on a real network.

import type { MockJob } from "./fixtures.ts";

const GROUPS = ["project", "job", "client", "worker", "kind"];
const KINDS = ["job", "runner"];
const RUN_KINDS = ["gate", "related", "ordinary", "ci", "upgrade", "hold"];
const RESULTS: Record<string, string[]> = {
  passed: ["passed"], failed: ["failed", "timed_out", "interrupted"], cancelled: ["cancelled", "stuck"],
};
const BRANCHES = ["main", "fix/timeouts", "feature/login", "feature/50%-off", "release/1.2"];
const PROJECTS = ["example-app", "example-api", "example-web"];

// A row's kind, as coordinator/run_kinds.py names it.
export function runKindOf(row: MockJob): string {
  if (row.run_kind) return String(row.run_kind);
  if (row.kind === "runner") return "ci";
  if (row.kind === "upgrade" || row.kind === "hold") return String(row.kind);
  return row.scope ? "related" : row.gate ? "gate" : "ordinary";
}

// 120 rows a minute apart, newest first, varied from the fixtures' finished jobs.
export function historyRows(recent: MockJob[], now: number): MockJob[] {
  return Array.from({ length: 120 }, (_, i) => {
    const base = recent[i % recent.length];
    const finished = now - 700 - 60 * i;
    const own = base.kind === "job" && i >= recent.length;
    return {
      ...base, job_id: `${base.job_id}${String(i).padStart(3, "0")}`, finished_at: finished, started_at: finished - 200,
      ...(own ? { project: PROJECTS[i % PROJECTS.length], branch: BRANCHES[i % BRANCHES.length] } : {}),
    };
  });
}

export function answerHistory(rows: MockJob[], query: URLSearchParams): { status: number; body: unknown } {
  const kind = query.get("kind"), result = query.get("result"), runKind = query.get("run_kind");
  const q = (query.get("q") ?? "").trim().toLowerCase();
  if (kind && !KINDS.includes(kind)) return { status: 400, body: `kind must be one of ${KINDS.join(", ")}` };
  if (result && !RESULTS[result]) return { status: 400, body: `result must be one of ${Object.keys(RESULTS).join(", ")}` };
  if (runKind && !RUN_KINDS.includes(runKind)) return { status: 400, body: `run_kind must be one of ${RUN_KINDS.join(", ")}` };
  const before = query.get("before") ? Number(query.get("before")) : null;
  const from = query.get("from") ? Number(query.get("from")) : null, to = query.get("to") ? Number(query.get("to")) : null;
  const limit = Math.max(1, Math.min(200, Number(query.get("limit") ?? 50)));
  const ofResult = (row: MockJob, name: string) => RESULTS[name].includes(String(row.shown_state));
  // Every filter but `skip`, so each count leaves out its own (history_counts.py).
  const keeps = (row: MockJob, skip?: string) => [...KINDS, "upgrade", "hold"].includes(row.kind)
    && GROUPS.every((name) => !query.get(name) || row[name] === query.get(name))
    && (skip === "result" || !result || ofResult(row, result))
    && (skip === "run_kind" || !runKind || runKindOf(row) === runKind)
    && (from === null || Number(row.finished_at) >= from) && (to === null || Number(row.finished_at) < to)
    && (!q || ["project", "job", "branch"].some((name) => String(row[name] ?? "").toLowerCase().includes(q)));
  const page = rows.filter((row) => keeps(row) && (before === null || Number(row.finished_at) < before)).slice(0, limit)
    .map((row): MockJob => ({ ...row, run_kind: runKindOf(row) }));
  const more = page.length === limit;
  const choices = Object.fromEntries(GROUPS.map((name) => [name,
    [...new Set(rows.filter((row) => KINDS.includes(row.kind)).map((row) => row[name]).filter(Boolean))].sort()]));
  const any = rows.filter((row) => keeps(row, "result"));
  const ended = Object.fromEntries(Object.keys(RESULTS).map((name) => [name, any.filter((row) => ofResult(row, name)).length]));
  const counts = { total: any.length, ...ended, other: any.length - Object.values(ended).reduce((a, b) => a + b, 0) };
  const byKind = rows.filter((row) => keeps(row, "run_kind"));
  const kinds = Object.fromEntries(RUN_KINDS.map((name) => [name, byKind.filter((row) => runKindOf(row) === name).length]));
  return { status: 200, body: { jobs: page, next_before: more ? page.at(-1)?.finished_at : null,
                                ...(before === null ? { choices, counts, kinds } : {}) } };
}
