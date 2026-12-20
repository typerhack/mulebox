// Away mode in the node's station (M27.10, page B): on, until when and what is left, who turned
// it on, and "Turn off now", asked inline first; off, that the node is reached on the LAN only and
// how to turn it on from a dev machine (it asks a code, which this page does not take yet).
// Turning it off lowers exposure, so it asks no code.

import { House } from "lucide-react";
import { useState } from "react";

import { awayWords, type RemoteBody } from "../../lib/remote";
import { turnAwayOff } from "../../state/remote";
import { Button } from "../../ui/Button";
import { Command } from "./Command";

export function AwayBlock({ body, now, can }: { body: RemoteBody; now: number; can: boolean }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const words = awayWords(body, now);
  if (!body.away?.on) {
    return (
      <div className="grid gap-2">
        <p className="text-lg font-semibold">{words.title}</p>
        <p className="text-sm text-ink-2">The node is reached on the LAN only. To turn it on, from a dev machine at home, with a code from your authenticator app:</p>
        <Command text="mulebox away on --for 2h" />
        <p className="text-sm text-ink-2">It ends by itself: after 12 hours when no length is given, at most after 7 days.</p>
      </div>
    );
  }
  const off = async () => {
    setBusy(true);
    const refused = await turnAwayOff();
    setBusy(false);
    setProblem(refused);
    if (!refused) setAsking(false);
  };
  return (
    <div className="grid gap-2">
      <p className="flex flex-wrap items-baseline gap-x-3">
        <b className="text-lg font-semibold">{words.title}</b>
        {words.left && <span className="num text-sm text-ink-2">{words.left}</span>}
      </p>
      <p className="text-sm text-ink-2">
        {body.away.set_by ? <>Turned on by <b className="font-medium text-ink-1">{body.away.set_by}</b>. </> : null}It ends by itself.
      </p>
      {can && !asking && (
        <p><Button onClick={() => { setAsking(true); setProblem(null); }}><House aria-hidden className="size-icon-s" />Turn off now</Button></p>
      )}
      {can && asking && (
        <div className="rl-ask" role="group" aria-label="Turn away mode off">
          <p className="text-sm"><b className="font-semibold">Turn away mode off?</b>{" "}
            <span className="text-ink-2">Devices away are refused at once and the gateway stops dialling the relay. Turning it on again asks a code.</span></p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setAsking(false)} disabled={busy}>Keep it on</Button>
            <Button tone="danger" onClick={() => void off()} disabled={busy}><House aria-hidden className="size-icon-s" />Turn off now</Button>
          </div>
        </div>
      )}
      {problem && <p role="alert" className="text-sm text-ink-1">{problem}</p>}
    </div>
  );
}
