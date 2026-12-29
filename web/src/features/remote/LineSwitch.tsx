// The two switches over the lines board (M27.11): away mode, which lets in dev machines until a
// time, and the one that lets in nodes in other places until it is switched off. Off lowers
// exposure, so it asks no code, only once inline. On stays a command on a dev machine at home, as
// it switches the relay on the VPS too, which the node cannot reach.

import { Lock, LockOpen } from "lucide-react";
import { useState, type ReactNode } from "react";

import { awayWords, when, type RemoteBody } from "../../lib/remote";
import { letNodesOut, turnAwayOff } from "../../state/remote";
import { Button } from "../../ui/Button";
import { Command } from "./Command";

interface Props { body: RemoteBody; now: number; can: boolean }
interface Say { on: boolean; word: string; more?: string | null; command: string; ask: string; happens: ReactNode; off: () => Promise<string | null>; can: boolean }

function LineSwitch({ on, word, more, command, ask, happens, off, can }: Say) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const Icon = on ? LockOpen : Lock;
  const go = async () => {
    setBusy(true);
    const refused = await off();
    setBusy(false);
    setProblem(refused);
    if (!refused) setAsking(false);
  };
  return (
    <>
      <span className="lb-sw">
        <b><Icon aria-hidden className="size-icon-s" />{word}</b>
        {more && <span className="num">{more}</span>}
        {on && can && !asking && <Button onClick={() => { setAsking(true); setProblem(null); }}>Turn off</Button>}
        {!on && <><span>Turn on from a dev machine at home:</span><Command text={command} /></>}
      </span>
      {on && can && asking && (
        <div className="rl-ask lb-ask" role="group" aria-label={ask}>
          <p className="text-sm"><b className="font-semibold">{ask}</b> <span className="text-ink-2">{happens}</span></p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setAsking(false)} disabled={busy}>Keep it on</Button>
            <Button tone="danger" onClick={() => void go()} disabled={busy}>Turn off now</Button>
          </div>
          {problem && <p role="alert" className="text-sm text-ink-1">{problem}</p>}
        </div>
      )}
    </>
  );
}

export function AwaySwitch({ body, now, can }: Props) {
  const words = awayWords(body, now);
  return (
    <LineSwitch on={Boolean(body.away?.on)} word={words.title} more={words.left} can={can} off={turnAwayOff}
      command="mulebox away on --for 2h" ask="Turn away mode off?"
      happens="Dev machines away are refused at once. Turning it on again asks a code." />
  );
}

// With the relay's own switch above it (RelayPanel) the board only says how it stands.
export function AwayState({ body, now }: { body: RemoteBody; now: number }) {
  const { on, always, until } = body.away ?? { on: false }, Icon = on ? LockOpen : Lock;
  return (
    <span className="lb-sw"><b><Icon aria-hidden className="size-icon-s" />{!on ? "Not let in" : always || !until ? "Let in, always" : "Let in"}</b>
      {on && !always && until && <span className="num">until {when(until, now)}</span>}</span>
  );
}

export function NodesSwitch({ body, now, can }: Props) {
  if (!body.far) return <span className="lb-sw">This node's gateway is older and knows no nodes in other places yet.</span>;
  const { on, since } = body.far;
  return (
    <LineSwitch on={on} word={on ? "Let in" : "Not let in"} more={on && since ? `since ${when(since, now)}` : null} can={can} off={letNodesOut}
      command="mulebox remote nodes on" ask="Let nodes in other places in no more?"
      happens="They are cut off at once, and a job running on one counts as interrupted after 2 minutes. Letting them in again asks a code." />
  );
}
