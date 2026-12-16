// The History page's filters (docs/interfaces-m2.md, /api/history): the Statistics page's
// own but Type (lib/stats.ts FILTERS), the job name, the result, the kind of run, a search and
// the period (lib/periods.ts). They live in the hash, `#/history?project=example-app&q=main`, so
// a reload and a shared link keep them. With no period in the hash the page shows today.

import { DEFAULT_PERIOD, isPeriod, periodRange, type Period } from "./periods";
import { FILTERS, type Dim } from "./stats";

export type HistoryKey = Dim | "result" | "q" | "run_kind" | "period" | "from" | "to";
export type HistoryFilters = Partial<Record<HistoryKey, string>>;

export const RESULTS: [string, string][] = [["passed", "Passed"], ["failed", "Failed"], ["cancelled", "Cancelled"]];
// The dropdowns after Kind, in order: the Statistics page's but Type (Kind says more), then job name and result.
export const HISTORY_FILTERS: [Dim | "result", string, string][] = [
  ...FILTERS.filter(([key]) => key !== "kind"), ["job", "Job name", "All job names"], ["result", "Result", "All results"]];
// The filters "Clear filters" clears: not the period, which is a view of its own.
const CLEARED: HistoryKey[] = ["run_kind", ...HISTORY_FILTERS.map(([key]) => key), "q"];
// What the hash may hold.
const KEYS: HistoryKey[] = [...CLEARED, "period", "from", "to"];
export const SEARCH_MS = 300;

// Kind's choice for every job an agent or the owner sent (full gate, related and ordinary): the
// node's older `kind=job` filter, which every node applies, sent in place of `run_kind`.
export const AGENT_JOBS = "job";
export const AGENT_KINDS = ["gate", "related", "ordinary"];

// The filters in a hash such as `#/history?run_kind=gate&q=fix`; unknown names are left out. An
// older link's Type filter keeps what it chose: `kind=runner` is the CI run kind, `kind=job`
// every agent job (AGENT_JOBS).
export function parseHistoryHash(hash: string): HistoryFilters {
  const at = hash.indexOf("?");
  if (at < 0) return {};
  const found: HistoryFilters = {};
  const query = new URLSearchParams(hash.slice(at + 1));
  query.forEach((value, key) => {
    if ((KEYS as string[]).includes(key) && value) found[key as HistoryKey] = value;
  });
  const older = { runner: "ci", job: AGENT_JOBS }[query.get("kind") ?? ""];
  if (older && !found.run_kind) found.run_kind = older;
  if (found.period && !isPeriod(found.period)) delete found.period;
  return found;
}

export const periodOf = (filters: HistoryFilters): Period => (isPeriod(filters.period) ? filters.period : DEFAULT_PERIOD);

const asQuery = (filters: HistoryFilters, keys: HistoryKey[] = KEYS) =>
  new URLSearchParams(keys.filter((key) => filters[key]).map((key) => [key, filters[key] as string]));

export function historyHash(filters: HistoryFilters): string {
  const query = asQuery(filters).toString();
  return query ? `#/history?${query}` : "#/history";
}

// The request for one page: the filters, the period as a range and, after the first page,
// where it left off.
export function historyUrl(filters: HistoryFilters, before: number | null, limit = 50, now = new Date()): string {
  const query = asQuery(filters, CLEARED);
  if (filters.run_kind === AGENT_JOBS) { query.delete("run_kind"); query.set("kind", "job"); }
  const range = periodRange(periodOf(filters), filters.from, filters.to, now);
  if (range.from !== undefined) query.set("from", String(range.from));
  if (range.to !== undefined) query.set("to", String(range.to));
  query.set("limit", String(limit));
  if (before !== null) query.set("before", String(before));
  return `/api/history?${query}`;
}

export const anyFilter = (filters: HistoryFilters) => CLEARED.some((key) => filters[key]);
// The filters cleared, the period kept.
export const cleared = (filters: HistoryFilters): HistoryFilters =>
  ({ period: filters.period, from: filters.from, to: filters.to });

// Swap the hash in place: a filter is not a step back, so it adds no browser history. The
// hashchange it sends lets the router and the page read the new filters.
export function setHistoryHash(filters: HistoryFilters) {
  const hash = historyHash(filters);
  if (window.location.hash === hash) return;
  window.history.replaceState(window.history.state, "", hash);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

// Calls `run` once `ms` have passed with no new call; `cancel` drops a waiting call.
export function debounce<A extends unknown[]>(run: (...args: A) => void, ms: number) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const call = (...args: A) => {
    clearTimeout(timer);
    timer = setTimeout(() => run(...args), ms);
  };
  call.cancel = () => clearTimeout(timer);
  return call;
}
