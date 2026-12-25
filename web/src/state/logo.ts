// The logo, one for every browser and kept on the node (M31.6): a pick is shown at once, sent, and
// put back with the reason when the node refuses it. Another viewer's pick comes with the machines
// panel (state/live.ts). Until somebody picks, a browser shows the one it kept from before.

import { post, problemText } from "../lib/api";
import { LOGO_KEYS, type LogoKey } from "../lib/logos";
import { carriedLogoAt, dropOwnLogo, logoStore, showLogo } from "../lib/prefs";
import { createStore, useStore } from "../lib/store";
import { applied, forgetApplied } from "./applied";

interface Picked { logo: string; at: number }
// `at`: when the node's logo was picked; null while it has none.
export const nodeLogoStore = createStore<{ at: number | null; problem: string | null }>({ at: carriedLogoAt, problem: null });
export const useNodeLogo = () => useStore(nodeLogoStore);

let sending = false;
let wanted: LogoKey | null = null;     // picked while another pick was on its way
let missed: Picked | null = null;      // heard while a pick was on its way

function take(said: Picked) {
  const { at } = nodeLogoStore.get();
  if ((at !== null && said.at <= at) || !(LOGO_KEYS as string[]).includes(said.logo)) return;
  nodeLogoStore.set((had) => ({ ...had, at: said.at }));
  dropOwnLogo();
  if (logoStore.get() !== said.logo) showLogo(said.logo as LogoKey);
}

export function heardLogo(said: Picked | null | undefined) {
  if (!said) return;
  if (sending) missed = said;
  else take(said);
}

export async function pickLogo(key: LogoKey): Promise<void> {
  const before = logoStore.get();
  showLogo(key);
  wanted = key;
  if (sending) return;  // sent after the one on its way, so the last pick is the one that stays
  sending = true;
  let stands = before;
  nodeLogoStore.set((had) => ({ ...had, problem: null }));
  forgetApplied();
  while (wanted) {
    const next: LogoKey = wanted;
    wanted = null;
    try {
      const { at } = await post<Picked>("/api/logo", { logo: next });
      stands = next;
      dropOwnLogo();
      nodeLogoStore.set({ at, problem: null });
      if (!wanted) applied("Saved for every browser.");
    } catch (failure) {
      if (!wanted) {
        showLogo(stands);
        nodeLogoStore.set((had) => ({ ...had, problem: problemText(failure) }));
      }
    }
  }
  sending = false;
  if (missed) take(missed);
  missed = null;
}
