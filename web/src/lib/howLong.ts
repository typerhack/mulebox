// For how long remote access is turned on (M36.2; docs/design-system/m36/relay-on.html, option B):
// a few lengths, one of the owner's own, or until it is turned off. The gateway and the relay take
// 5 minutes to 7 days.

export type Pick = "3h" | "5h" | "8h" | "12h" | "own" | "always";
export type Length = { seconds: number } | { always: true };

export const PICK_WORDS: Record<Pick, string> = {
  "3h": "3 hours", "5h": "5 hours", "8h": "8 hours", "12h": "12 hours", own: "My own time", always: "Until I turn it off" };
export const SHORTEST_S = 300, LONGEST_S = 7 * 86400;
export const OWN_HINT = "Minutes, hours or days, such as 90m, 8h or 2d. At most 7 days.";
const UNIT: Record<string, number> = { m: 60, h: 3600, d: 86400 };

// "90m", "8 h" or "2d" in seconds; null for anything else, or outside what is taken.
export function ownSeconds(text: string): number | null {
  const found = /^\s*(\d{1,5})\s*([mhd])\s*$/i.exec(text);
  const seconds = found ? Number(found[1]) * UNIT[found[2].toLowerCase()] : 0;
  return seconds >= SHORTEST_S && seconds <= LONGEST_S ? seconds : null;
}

export function lengthOf(pick: Pick, own: string): Length | null {
  if (pick === "always") return { always: true };
  const seconds = pick === "own" ? ownSeconds(own) : ownSeconds(pick);
  return seconds === null ? null : { seconds };
}
