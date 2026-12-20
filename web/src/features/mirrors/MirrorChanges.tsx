// The changes to one list of image sources, newest first: what each did, who made it (the owner
// on the dashboard, an agent, or mulebox in a terminal) and when (coordinator/image_sources.py
// keeps every one).

import { Bot, Monitor, SquareTerminal, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { dayTime } from "../../lib/format";
import { changeText, whoText, type MirrorChange } from "../../lib/mirrors";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";

const ICONS: Record<string, LucideIcon> = { dashboard: Monitor, agent: Bot, terminal: SquareTerminal };
const SHOWN = 5;

export function MirrorChanges({ project, changes, now }: { project: string | null; changes: MirrorChange[]; now: number }) {
  const [all, setAll] = useState(false);
  const mine = changes.filter((change) => change.project === project);
  if (!mine.length) {
    return <p className="text-sm text-ink-2">{changes.length ? "No changes to this list yet." : "No changes yet. Each one is kept here with who made it: the owner, an agent or a terminal."}</p>;
  }
  const shown = all ? mine : mine.slice(0, SHOWN);
  return (
    <>
      <ul className="mir-log">
        {shown.map((change, i) => {
          const who = whoText(change);
          const Icon = ICONS[who.kind];
          return (
            <li key={`${change.at}-${i}`}>
              <Icon aria-hidden className="size-icon text-ink-2" />
              <span className="min-w-0 break-words"><WithCode text={changeText(change, mine[i + 1])} codeClassName="font-mono text-sm text-ink-1" /></span>
              <small>{who.text}. <span className="num">{dayTime(change.at, now)}</span></small>
            </li>
          );
        })}
      </ul>
      {mine.length > SHOWN && (
        <Button className="justify-self-start" onClick={() => setAll(!all)}>{all ? `Show the last ${SHOWN}` : `Show all ${mine.length}`}</Button>
      )}
    </>
  );
}
