// The last changes to the light jobs, newest first: what each did, who made it and when
// (coordinator/light_state.py keeps them).

import { Bot, Monitor, SquareTerminal, type LucideIcon } from "lucide-react";

import { dayTime } from "../../lib/format";
import { lightChangeText, type LightChange } from "../../lib/light";
import { whoText } from "../../lib/mirrors";

const ICONS: Record<string, LucideIcon> = { dashboard: Monitor, agent: Bot, terminal: SquareTerminal };
const SHOWN = 5;

export function LightChanges({ changes, now }: { changes: LightChange[]; now: number }) {
  if (!changes.length) return <p className="text-sm text-ink-2">No changes yet. Each one is kept here with who made it.</p>;
  return (
    <ul className="mir-log">
      {changes.slice(0, SHOWN).map((change, i) => {
        const who = whoText(change), Icon = ICONS[who.kind];
        return (
          <li key={`${change.at}-${i}`}>
            <Icon aria-hidden className="size-icon text-ink-2" />
            <span className="min-w-0 break-words">{lightChangeText(change)}</span>
            <small>{who.text}. <span className="num">{dayTime(change.at, now)}</span></small>
          </li>
        );
      })}
    </ul>
  );
}
