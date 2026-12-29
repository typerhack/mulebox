// Somebody used the decoy on a relay's VPS (design.md, A decoy on the VPS): under To answer on every page of
// the node's dashboard until seen, and back when it is used again. It stops nothing by itself, as whoever
// holds the VPS could otherwise shut the owner out.

import { Siren } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { dayTime } from "../../lib/format";
import type { DecoyUsed } from "../../lib/relays";
import { useStore } from "../../lib/store";
import { decoySeen } from "../../state/remote";
import { Button, LinkButton } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { Refused } from "./CodeField";

function when({ count, first, last, from }: DecoyUsed, now: number): string {
  const by = from ? `from ${from}` : "from an unknown address";
  if (count === 1) return `Once, ${dayTime(last, now)}, ${by}.`;
  return `${count} times since ${dayTime(first, now)}, the last one ${dayTime(last, now)}, ${by}.`;
}

function Used({ used }: { used: DecoyUsed }) {
  const token = useStore(tokenStore), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const seen = async () => {
    setBusy(true);
    setProblem(await decoySeen(used.relay, used.through));
    setBusy(false);
  };
  return (
    <NoticeBody head={`Somebody used the decoy token from ${used.name}'s VPS.`}
      rest={<>It lies only there, where root alone reads it: take that VPS as broken into. {when(used, Date.now() / 1000)} It let nobody in.</>}
      who={(
        <ol className="grid list-decimal gap-1 pl-4 text-ink-2">
          <li>Turn the relay off: its switch is on Remote access.</li>
          <li>Install the VPS again from nothing. Do not clean it up.</li>
          <li>Remove the relay here and add it with its new home token. Every machine then gets a new token too.</li>
        </ol>
      )}>
      <LinkButton href="#/remote">Go to its switch</LinkButton>
      <Button tone="ghost" disabled={!token || busy} onClick={() => void seen()}>Seen</Button>
      <Refused text={problem} />
    </NoticeBody>
  );
}

export const decoyNotices = (all: DecoyUsed[]): Notice[] => all.map((used) => ({
  id: `decoy:${used.relay}`, group: "answer", level: "danger", Icon: Siren, content: <Used used={used} /> }));
