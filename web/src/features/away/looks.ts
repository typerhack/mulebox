// A relay's icon by its state, and the node's lock there in words, for one relay and for several.

import { CircleCheck, CircleDashed, RouteOff, type LucideIcon } from "lucide-react";

import type { Says } from "../../lib/relayWords";
import { when } from "../../lib/remote";
import type { Lock } from "../../state/relaySwitch";

export const LOOK: Record<Says["look"], [LucideIcon, string]> = { on: [CircleCheck, "text-passed"], off: [RouteOff, "text-ink-2"], unknown: [CircleDashed, "text-ink-2"] };

export const lockWords = (lock: Lock, node: string, now: number, several = false) => (!lock.on ? `${node}'s own lock is shut${several ? " here, so nobody gets in by this relay" : ", so nobody gets in from away"}.`
  : `${node}'s own lock is open ${lock.always || !lock.until ? "until it is turned off" : `until ${when(lock.until, now)}`}, and it is ${lock.connected ? "connected to the relay" : "not connected to the relay"}.`);
