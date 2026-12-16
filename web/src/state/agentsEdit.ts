// The Agents option as the Settings window holds it: the viewer's pick until Save, over what
// the coordinator stores (state/asks.ts reads it with the settings history).

import type { AgentsOption } from "../lib/asks";
import { createStore, useStore } from "../lib/store";
import { asksStore, saveAgents } from "./asks";

export const agentsPickStore = createStore<AgentsOption | null>(null);

// A pick of what is stored already is no edit, so it is never sent over a change made since.
export const pickAgents = (option: AgentsOption) =>
  agentsPickStore.set(option === (asksStore.get().body?.agents ?? null) ? null : option);
// Read again with the history: a pick the coordinator now stores is dropped the same way.
asksStore.subscribe(() => {
  const picked = agentsPickStore.get();
  if (picked !== null && picked === asksStore.get().body?.agents) agentsPickStore.set(null);
});

export const discardAgents = () => agentsPickStore.set(null);

// The pick when it differs from what is stored, else null.
export function agentsChange(): AgentsOption | null {
  const picked = agentsPickStore.get(), saved = asksStore.get().body?.agents ?? null;
  return picked !== null && picked !== saved ? picked : null;
}

export async function saveAgentsPick(): Promise<string | null> {
  const picked = agentsChange();
  if (!picked) return null;
  const problem = await saveAgents(picked);
  if (problem) return `Not saved. ${problem}`;
  if (agentsPickStore.get() === picked) agentsPickStore.set(null);
  return null;
}

export const useAgentsPick = () => useStore(agentsPickStore);
