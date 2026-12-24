// The owner's 2FA for the stand-in API: MULEBOX_MOCK_2FA is `on` (the default, unless
// MULEBOX_MOCK_PASSWORD is `no2fa`), `off`, `key` or `cannot`. The key ABCD-EFGH-JKLM-NPQR and the
// code 123456 are right; five wrong keys end it. The QR code is noise that holds nothing.

type Body = Record<string, unknown>;
const KEY = "ABCD-EFGH-JKLM-NPQR", now = () => Date.now() / 1000;
const state = { is: process.env.MULEBOX_MOCK_2FA ?? (process.env.MULEBOX_MOCK_PASSWORD === "no2fa" ? "key" : "on"), since: now() - 86400 * 9, until: now() + 660, tries: 5 };

export const twoFactorOn = () => state.is === "on";
export const twoFactorBody = (editable: boolean): Body => ({ state: state.is, editable, plain: true,
  ...(state.is === "on" ? { since: state.since } : state.is === "key" ? { key_until: state.until } : {}) });

function noise(): string[] {
  let seed = 7;
  const eye = (x: number, y: number) => [[0, 0], [38, 0], [0, 38]].map(([ex, ey]) => [x - ex, y - ey]).find(([a, b]) => a >= -1 && a < 8 && b >= -1 && b < 8);
  return Array.from({ length: 45 }, (_, y) => Array.from({ length: 45 }, (_, x) => {
    seed = (seed * 16807) % 2147483647;
    const at = eye(x, y);
    if (!at) return seed % 2 ? "1" : "0";
    const ring = Math.max(Math.abs(at[0] - 3), Math.abs(at[1] - 3));
    return ring === 3 || ring < 2 ? "1" : "0";
  }).join(""));
}

export function twoFactorPost(path: string, said: Body): [number, Body] {
  const no = (error: string, message: string): [number, Body] => [409, { error, message }];
  if (state.is === "on") return no("remote.two_factor_set", "2FA is set up already: nothing changed");
  if (state.is !== "key") return no("remote.setup_key_expired", "no one-time key is waiting");
  if (said.key !== KEY) {
    state.tries -= 1;
    if (!state.tries) state.is = "off";
    return state.tries ? no("remote.setup_key_wrong", `that is not the one-time key; ${state.tries} more tries`) : no("remote.setup_key_expired", "that was the last wrong key");
  }
  if (path.endsWith("/begin")) return [200, { ok: true, secret: "MULEBOXEXAMPLE234567ABCDEFGHJKLM", qr: noise(), label: "build-1", until: state.until }];
  if (said.code !== "123456") return no("remote.code_wrong", "that is not the code the app shows now");
  state.is = "on"; state.since = now();
  return [200, { ok: true, two_factor: "set" }];
}
