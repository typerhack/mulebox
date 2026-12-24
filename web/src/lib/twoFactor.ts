// The owner's two-factor codes (M35.3; docs/design.md, 2FA without a relay), without React: the
// shapes of `/api/two-factor`, and what is said about it in words.

export interface TwoFactorBody {
  state: "on" | "off" | "key" | "cannot" | "unknown";  // key: a one-time key was made and waits to be typed
  since?: number | null;
  key_until?: number;
  why?: string;                            // unknown: what the node said
  editable: boolean;
  plain: boolean;                          // on the network without HTTPS
}
export interface Shown { secret: string; qr: string[]; label: string; until: number }

export const IN_TERMINAL = "mulebox 2fa setup";
export const ON_PAGE = "mulebox 2fa setup --on-page";
export const KEY_SIGNS = 19;  // four groups of four, with their dashes

const day = (at: number, year = false) => new Date(at * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) });
export const sinceWords = (at?: number | null) => (at ? `Since ${day(at, true)}.` : "");

export function twoFactorWords(body: TwoFactorBody | null): string {
  if (!body) return "Reading";
  if (body.state === "on") return body.since ? `On since ${day(body.since)}` : "On";
  return body.state === "unknown" ? "Not known" : body.state === "cannot" ? "Not on this node" : body.state === "key" ? "Waiting for its key" : "Off";
}

// The key as it is read off the terminal: capitals, a dash after every four.
export const keyTyped = (text: string) =>
  (text.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 16).match(/.{1,4}/g) ?? []).join("-");

export const secretGroups = (secret: string) => (secret.match(/.{1,4}/g) ?? []).join(" ");
export const minutesLeft = (until: number, now: number) => Math.max(1, Math.ceil((until - now) / 60));

// What a refused key means here; anything else in the node's own words.
export function keyProblem(error: string, message: string): string {
  if (error === "remote.setup_key_wrong") {
    const left = /(\d+) more/.exec(message)?.[1];
    return `Wrong key${left ? `: ${left} ${left === "1" ? "try" : "tries"} left` : ""}. Nothing was shown.`;
  }
  if (error === "remote.setup_key_expired") return `No key is waiting: it was used, ran out after 15 minutes, or had five wrong tries. Run \`${ON_PAGE}\` again for a new one.`;
  if (error === "remote.two_factor_set") return "2FA is on already; this page is reading it again.";
  return message;
}
