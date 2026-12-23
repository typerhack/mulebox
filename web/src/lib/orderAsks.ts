// An agent's suggestion to change a system's order of nodes (M27.11, part 2 of
// docs/design-system/m27/placement.html; coordinator/order_asks.py), and what it changes in words.

import { systemName, waitText } from "./placement";
import type { PauseBy } from "./pauses";

export interface AskStep { node: string; wait_s: number; far: boolean }
export interface OrderAsk {
  system: string;
  now: AskStep[];
  steps: AskStep[];
  why: string;
  by?: PauseBy | null;
  at: number;
  code: boolean;         // approving it takes the owner's code, as more source would leave home
}

export const askKey = (ask: OrderAsk) => `${ask.system}:${ask.at}`;
const names = (steps: AskStep[]) => steps.map((step) => step.node).join(" ");

// The nodes whose wait it changes; the first one's counts for nothing.
export const changedWaits = (ask: OrderAsk) => ask.steps.filter((step, at) =>
  at > 0 && ask.now.some((one, was) => was > 0 && one.node === step.node && one.wait_s !== step.wait_s));

// "suggests a shorter wait before office-1", else a new order for the system.
export function suggests(ask: OrderAsk): string {
  const changed = changedWaits(ask);
  if (names(ask.now) !== names(ask.steps) || changed.length !== 1) return `suggests another order for ${systemName(ask.system)} jobs`;
  const [step] = changed, was = ask.now.find((one) => one.node === step.node)!;
  return `suggests a ${step.wait_s < was.wait_s ? "shorter" : "longer"} wait before ${step.node}`;
}

// The order as a sentence, for a screen reader: "home-1, after 30 s home-2, after 5 min office-1".
export const orderText = (steps: AskStep[]) => steps.map((step, at) => (at ? `after ${waitText(step.wait_s)} ${step.node}` : step.node)).join(", ");
