// How long remote access is turned on: the choice, what it means under it, and a field for a time of
// the owner's own (M36.2, docs/design-system/m36/relay-on.html). Used on the node's page and on a dev
// machine's own.

import { Infinity as Always } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { clockTime, dayTime } from "../../lib/format";
import { lengthOf, OWN_HINT, PICK_WORDS, type Length, type Pick } from "../../lib/howLong";
import { Segmented } from "../../ui/Segmented";
import { Note } from "./Note";

export function useHowLong(first: Pick): { pick: Pick; setPick: (pick: Pick) => void; own: string; setOwn: (own: string) => void; length: Length | null } {
  const [pick, setPick] = useState<Pick>(first), [own, setOwn] = useState("2d");
  return { pick, setPick, own, setOwn, length: lengthOf(pick, own) };
}

interface Props { how: ReturnType<typeof useHowLong>; picks: Pick[]; now: number; always: ReactNode; disabled?: boolean }

export function HowLong({ how, picks, now, always, disabled }: Props) {
  const id = useId(), { pick, length } = how;
  const ends = length && "seconds" in length ? now + length.seconds : null;
  return (
    <div className="grid gap-2">
      <span id={id} className="text-sm font-medium">How long</span>
      <Segmented<Pick> labelledBy={id} value={pick} onChange={how.setPick} disabled={disabled}
        choices={picks.map((value) => ({ value, label: PICK_WORDS[value] }))} />
      {pick === "own" && (
        <span className="flex flex-wrap items-center gap-2">
          <input className="rl-code num" type="text" aria-label="Your own time" aria-describedby={`${id}-o`} aria-invalid={!length} autoComplete="off"
            value={how.own} disabled={disabled} onChange={(event) => how.setOwn(event.target.value)} />
          <span id={`${id}-o`} className="text-sm text-ink-2">{OWN_HINT}</span>
        </span>
      )}
      {pick === "always" ? <Note Icon={Always}>{always}</Note>
        : ends && <p className="num text-sm text-ink-2">Turns off by itself at {length && "seconds" in length && length.seconds < 86400 ? clockTime(ends) : dayTime(ends, now)}.</p>}
    </div>
  );
}
