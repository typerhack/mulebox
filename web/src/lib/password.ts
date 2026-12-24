// The dashboard's password (M35.1; docs/design.md, The dashboard's password, from the dashboard),
// without React: the shapes of `/api/password`, and what is said about it in words.

export interface PasswordBody {
  lan: boolean;            // served to the network; else only the tunnel, which never asks
  set: boolean;
  editable: boolean;
  code?: boolean;          // this node can check the owner's 2FA code
  url?: string;
  range?: string;
  tls?: boolean;
  signed_in?: number;
  others?: number;         // signed in besides this browser
  here?: boolean;          // this browser is signed in (not on the tunnel)
  min?: number;
  max?: number;
}
export interface PasswordAsk { reason: string; who: string; asked_at: number }
export type Act = "set" | "change" | "out" | "remove";
export interface Proof { current?: string; code?: string }
export interface Refusal { error: string; message: string; wait_s: number }

export const PASSWORD_COMMAND = "mulebox dashboard password";
export const browsers = (count: number) => `${count} browser${count === 1 ? "" : "s"}`;
export const others = (count: number) => `${count} other browser${count === 1 ? "" : "s"}`;

export function passwordWords(body: PasswordBody | null): string {
  if (!body) return "Reading";
  if (!body.lan) return "Not needed, tunnel only";
  return body.set ? `On, ${browsers(body.signed_in ?? 0)} signed in` : "None, open to your network";
}

// What is wrong with a new password typed twice, by field; the server checks the length again.
export function wrongNew(first: string, again: string, min = 10): { first?: string; again?: string } {
  const length = [...first].length;
  return {
    ...(length < min ? { first: `Too short: ${length} character${length === 1 ? "" : "s"}, at least ${min} are needed.` } : {}),
    ...(first !== again ? { again: "Not the same as the one above." } : {}),
  };
}

export const waitText = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min${s % 60 ? ` ${s % 60} s` : ""}`);
