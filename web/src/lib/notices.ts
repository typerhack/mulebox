// Notices in one place (docs/design-system/m33/notices.html, option A, the user's pick): what
// every notice has in common, without React. A notice belongs to a group by what it asks of
// the owner, has a level for its icon, and can be hidden where the page allows it. A hidden
// notice comes back the next day if it still holds, and at once if it got worse.

export type Group = "stops" | "answer" | "know" | "done";
export type Level = "danger" | "warning" | "calm";   // calm: someone's choice or a fact, drawn in ink

export interface NoticeFacts {
  id: string;            // steady across redraws: what is hidden is remembered by it
  group: Group;
  level: Level;
  hideable?: boolean;
  count?: number;        // how many things it stands for, when one row says several (requests folded)
}

// The panel's order, top to bottom. "Done lately" is listed and never counted.
export const GROUPS: { id: Group; name: string }[] = [
  { id: "stops", name: "Stops work" }, { id: "answer", name: "To answer" },
  { id: "know", name: "To know" }, { id: "done", name: "Done lately" },
];

const RANK: Record<Level, number> = { calm: 0, warning: 1, danger: 2 };
export const rankOf = (level: Level) => RANK[level];

export interface Hidden { until: number; rank: number }   // seconds; the level's rank when it was hidden
export type HiddenMap = Record<string, Hidden>;

// The start of the next day on the viewer's clock, in seconds.
export function nextDay(now: number): number {
  const day = new Date(now * 1000);
  day.setHours(24, 0, 0, 0);
  return day.getTime() / 1000;
}

export const hiddenNow = (notice: NoticeFacts, hidden: HiddenMap, now: number): boolean => {
  const mark = hidden[notice.id];
  return Boolean(notice.hideable && mark && now < mark.until && rankOf(notice.level) <= mark.rank);
};

// Marks whose day has come: they are dropped, so the list stays small.
export function current(hidden: HiddenMap, now: number): HiddenMap {
  const left = Object.entries(hidden).filter(([, mark]) => now < mark.until);
  return left.length === Object.keys(hidden).length ? hidden : Object.fromEntries(left);
}

export function split<T extends NoticeFacts>(notices: T[], hidden: HiddenMap, now: number): { shown: T[]; put: T[] } {
  const put = notices.filter((notice) => hiddenNow(notice, hidden, now));
  return { shown: notices.filter((notice) => !put.includes(notice)), put };
}

export const countOf = (notices: NoticeFacts[]) => notices.reduce((sum, notice) => sum + (notice.count ?? 1), 0);

// What the mark says: how many wait for the owner, how many of them stop work, and the worst
// level among them. Done notices are not counted.
export interface Tally { count: number; stops: number; worst: Level | null }
export function tally(shown: NoticeFacts[]): Tally {
  const waiting = shown.filter((notice) => notice.group !== "done");
  const worst = waiting.reduce<Level | null>((had, notice) =>
    (had === null || rankOf(notice.level) > rankOf(had) ? notice.level : had), null);
  return { count: countOf(waiting), stops: waiting.filter((notice) => notice.group === "stops").length, worst };
}

// "5 need you; 1 stops work", under the panel's title and as the mark's name.
export function tallyText({ count, stops }: Tally): string {
  if (!count) return "Nothing waits for you";
  const need = `${count} ${count === 1 ? "needs" : "need"} you`;
  return stops ? `${need}; ${stops} ${stops === 1 ? "stops" : "stop"} work` : need;
}
