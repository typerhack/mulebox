// Dragging a waiting row to its place (M33.5, the user's pick: option A of
// docs/design-system/m33/drag-order.html). Pure: the list as it would stand, how far up a held
// row may go, the place in the whole line it lands on, and the moves that take it there. The
// rows are one machine's line; their `position`s are the whole line's, so a move to a place is
// the same `up` or `down` the arrows send, repeated (coordinator/line_moves.py).

import type { Job } from "./types";

// The list with the held row at `index` of it, the others in their order.
export function arranged(rows: Job[], held: string, index: number): Job[] {
  const row = rows.find((j) => j.job_id === held);
  if (!row) return rows;
  const rest = rows.filter((j) => j.job_id !== held);
  rest.splice(Math.min(Math.max(index, 0), rest.length), 0, row);
  return rest;
}

// The first index a held row may take: a boosted job goes first, so a row that is not boosted
// stays under the boosted rows at the top.
export function floorOf(rows: Job[], held: string): number {
  const row = rows.find((j) => j.job_id === held);
  if (!row || row.boost) return 0;
  let floor = 0;
  for (const j of rows) {
    if (j.job_id === held) continue;
    if (!j.boost) break;
    floor += 1;
  }
  return floor;
}

// The place in the whole line the held row takes at `index` of its list: before the row it lands
// ahead of when it goes up, after the one it lands behind when it goes down. Null when it stays.
export function placeAt(rows: Job[], held: string, index: number): number | null {
  const from = rows.findIndex((j) => j.job_id === held);
  const row = rows[from];
  if (!row?.position || index === from) return null;
  const rest = rows.filter((j) => j.job_id !== held);
  const near = index < from ? rest[index] : rest[index - 1];
  return near?.position ?? null;
}

// The moves the arrows would send to go from `position` to `place`.
export function movesTo(position: number, place: number): { action: "up" | "down"; count: number } | null {
  if (place === position) return null;
  return place < position ? { action: "up", count: position - place } : { action: "down", count: place - position };
}

// The index a pointer at `y` points at, from the middles of the rows as drawn, the held row's
// own box left out.
export function indexAt(y: number, middles: number[]): number {
  const found = middles.findIndex((middle) => y < middle);
  return found === -1 ? middles.length : found;
}
