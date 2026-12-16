// A card whose job just ended (M33.15): today's card, as last heard, with its end drawn on its
// icon and said in words; it holds for its time (useHoldClock.ts), then fades and gives its
// height back while the cards under it close the gap (styles/ended.css). The list of held cards,
// and each one's clock by job id, are state/ended.ts: a card drawn again goes on where it was.

import { useEffect, useRef, useState } from "react";

import { cx } from "../../ui/cx";
import { clockOf, closeMs, leave, type HeldCard } from "../../state/ended";
import type { EndPhase } from "./EndBits";
import { JobCard } from "./JobCard";
import { useHoldClock } from "./useHoldClock";

// The running ring is drawn first, for a frame or two, so the close is seen from where it was.
const FRAME_MS = 32;

const phaseAt = (since: number, close: number): EndPhase => (since < FRAME_MS ? "ran" : since < FRAME_MS + close ? "shut" : "told");

export function EndedCard({ held, cores, total }: { held: HeldCard; cores: number | null | undefined; total: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [clock] = useState(() => clockOf(held.id));
  const [close] = useState(closeMs);
  const [phase, setPhase] = useState<EndPhase>(() => phaseAt(Date.now() - clock.shown, close));
  useEffect(() => {
    const since = Date.now() - clock.shown;
    const shut = since < FRAME_MS ? setTimeout(() => setPhase("shut"), FRAME_MS - since) : undefined;
    const told = since < FRAME_MS + close ? setTimeout(() => setPhase("told"), FRAME_MS + close - since) : undefined;
    return () => { clearTimeout(shut); clearTimeout(told); };
  }, [clock, close]);
  useHoldClock(ref, clock, FRAME_MS + close + held.hold_ms, () => leave(held.id));
  return (
    <div ref={ref} data-ended={held.state} className={cx("ended-slot", held.leaving && "ended-leaving")}>
      <div className="ended-clip">
        <JobCard job={held.job} cores={cores} total={total} end={{ state: held.state, drawn: held.drawn, phase }} />
      </div>
    </div>
  );
}
