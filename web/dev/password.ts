// The dashboard's password for the stand-in API: MULEBOX_MOCK_PASSWORD is `none` (the default),
// `on`, `no2fa`, `local`, or `asked` (none, and an agent asks for one). The code 123456 and the
// current password "correct horse" are right; four wrong ones wait 30 s, as the real page does.

import { twoFactorOn } from "./twoFactor.ts";

type Body = Record<string, unknown>;
const WHICH = process.env.MULEBOX_MOCK_PASSWORD ?? "none";
const now = () => Date.now() / 1000;
const state = { password: WHICH === "on" ? "correct horse" : null as string | null, others: WHICH === "on" ? 2 : 0, wrong: 0, until: 0 };
let ask = WHICH === "asked" ? { who: "Claude Code on alice-laptop", reason: "the dashboard is open to the whole office network", asked_at: now() - 120, state: "waiting" } : null;

export const passwordAsk = () => ask;
export function passwordBody(editable: boolean): Body {
  if (WHICH === "local") return { lan: false, set: false, editable: false };
  const set = state.password !== null;
  return { lan: true, set, code: twoFactorOn(), url: "http://192.168.1.50:8090", range: "192.168.1.0/24", tls: false, here: set,
           signed_in: set ? state.others + 1 : 0, others: set ? state.others : 0, min: 10, max: 1024, editable };
}

const no = (error: string, message: string, wait_s = 0): [number, Body] => [409, { error, message, wait_s }];
export function passwordPost(path: string, said: Body): [number, Body] {
  const had = state.password, act = path.split("/")[3];
  if (act === "not-now") { ask = null; return [200, { done: "not_now" }]; }
  const ended = state.others;
  if (act !== "sign-out") {
    if (said.current && had) {
      if (now() < state.until) return no("dashboard.password_wait", "Too many wrong tries.", Math.ceil(state.until - now()));
      if (said.current !== had) {
        state.wrong += 1;
        if (state.wrong > 3) state.until = now() + 30;
        return no("dashboard.password_wrong", "Wrong password. Nothing was changed.", state.wrong > 3 ? 30 : 0);
      }
    } else if (said.code !== "123456") return no("remote.code_wrong", "that code is wrong; type the one your app shows now");
    state.password = act === "remove" ? null : String(said.password);
    ask = null;
  }
  state.others = 0;
  return [200, { done: act ?? (had ? "changed" : "set"), ended: had ? ended : 0 }];
}
