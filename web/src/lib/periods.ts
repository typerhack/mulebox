// History's periods (M33.14): the buttons, the range each asks the node for in this browser's
// own days, and the count's sentence, "38 jobs today: 31 passed, 4 failed, 3 other". A custom
// period is two dates, both days whole. "All" is every job the node keeps, as History showed
// before periods, for links that mean every job of a project.

export type Period = "today" | "yesterday" | "7d" | "30d" | "all" | "custom";
export const PERIODS: [Period, string][] = [["today", "Today"], ["yesterday", "Yesterday"], ["7d", "Last 7 days"],
                                           ["30d", "Last 30 days"], ["all", "All"], ["custom", "Custom"]];
export const DEFAULT_PERIOD: Period = "today";
// Days from today: [first, past the last).
const DAYS: Partial<Record<Period, [number, number]>> = { today: [0, 1], yesterday: [-1, 0], "7d": [-6, 1], "30d": [-29, 1] };

export interface Counts { total: number; passed: number; failed: number; cancelled: number; other: number }

export const isPeriod = (text: string | undefined): text is Period => PERIODS.some(([key]) => key === text);

const midnight = (date: Date, days = 0) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days).getTime() / 1000;
// "2026-12-14" as this browser's midnight that day, or null for anything else.
function dateAt(text: string | undefined, days = 0): number | null {
  const found = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text ?? "");
  if (!found) return null;
  return new Date(Number(found[1]), Number(found[2]) - 1, Number(found[3]) + days).getTime() / 1000;
}
// A date input's value for a moment: "2026-12-14".
export const dateText = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;

// The range to ask for, in epoch seconds; a side left out is open.
export function periodRange(period: Period, from?: string, to?: string, now = new Date()): { from?: number; to?: number } {
  const days = DAYS[period];
  if (days) return { from: midnight(now, days[0]), to: midnight(now, days[1]) };
  if (period !== "custom") return {};
  const start = dateAt(from), end = dateAt(to, 1);
  return { ...(start === null ? {} : { from: start }), ...(end === null ? {} : { to: end }) };
}

// The period in words, for the count: "today", "in the last 7 days", "from 12 to 14 Dec".
export function periodWords(period: Period, from?: string, to?: string): string {
  if (period === "today" || period === "yesterday") return period;
  if (period === "7d") return "in the last 7 days";
  if (period === "30d") return "in the last 30 days";
  if (period === "all") return "kept on the node";
  const said = (text: string | undefined) => {
    const at = dateAt(text);
    return at === null ? null : new Date(at * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
  };
  const start = said(from), end = said(to);
  return start && end ? `from ${start} to ${end}` : start ? `since ${start}` : end ? `up to ${end}` : "kept on the node";
}

const number = (n: number) => n.toLocaleString("en-US");

// "38 jobs today: 31 passed, 4 failed, 3 other"; [the bold part, the rest].
export function countText(counts: Counts, words: string): [string, string] {
  const parts = ([["passed", counts.passed], ["failed", counts.failed], ["cancelled", counts.cancelled], ["other", counts.other]] as const)
    .filter(([, n]) => n > 0).map(([word, n]) => `${number(n)} ${word}`);
  return [`${number(counts.total)} ${counts.total === 1 ? "job" : "jobs"}`, `${words}${parts.length ? `: ${parts.join(", ")}` : ""}`];
}
