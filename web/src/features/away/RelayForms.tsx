// Starting a relay for a time, and stopping it, on a dev machine's own page (M36.2; RelaySwitch and
// RelayList). `id` names the relay where there are several, and `cuts` then says who loses what. While nodes in
// other places keep the relay on no time stops it, so only the start with no end is offered; a relay that is off
// says so when it is started, by refusing the time (`remote.relay_held`).

import { Power } from "lucide-react";
import { useState } from "react";

import type { Away } from "../../lib/away";
import type { Pick } from "../../lib/howLong";
import { losing } from "../../lib/relayWords";
import { useQueue } from "../../state/live";
import { startRelay, stopRelay, type RelayBody } from "../../state/relaySwitch";
import { Button } from "../../ui/Button";
import { CodeInput } from "../password/Fields";
import { codeReady, Refused } from "../remote/CodeField";
import { HowLong, useHowLong } from "../remote/HowLong";
import { WhichRelay } from "../remote/WhichRelay";

const PICKS: Pick[] = ["3h", "8h", "12h", "own", "always"];

export function Start({ body, id, now, onStarted, onCancel }: { body: RelayBody; id?: string; now: number; onStarted: () => void; onCancel?: () => void }) {
  const picked = useHowLong("8h"), [refusedTime, setRefusedTime] = useState(false), [code, setCode] = useState(""), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const { node, lock } = body, running = body.relay.state === "on";
  const opens = body.home && lock !== null && !lock.always, held = !opens && (body.relay.nodes === true || refusedTime);
  const how: typeof picked = held ? { ...picked, pick: "always", length: { always: true } } : picked;
  const old = opens && how.pick === "always" && !lock.can_always;
  const one = body.relays?.find((relay) => relay.id === id);
  const go = async () => {
    setBusy(true); setProblem(null);
    const said = await startRelay(how.length!, opens ? code : "", id, one?.url);
    setBusy(false); setCode("");
    if (said?.error === "remote.relay_held") setRefusedTime(true);
    else if (said) setProblem(said.message); else onStarted();
  };
  const ready = Boolean(how.length) && !busy && !old && (!opens || codeReady(code));
  return (
    <form className="grid gap-3" aria-label="Start the relay" onSubmit={(event) => { event.preventDefault(); if (ready) void go(); }}>
      {held && <p role={refusedTime ? "alert" : undefined} className="text-sm">Nodes in other places keep the relay on, so no time stops it. {running ? "It runs" : "You can start it"} until you turn it off.</p>}
      <HowLong how={how} picks={held ? ["always"] : PICKS} now={now} disabled={busy} always={
        <p className="text-ink-2"><b className="font-semibold text-ink-1">Until you turn it off.</b> The relay runs until it is stopped here or on its VPS, and starts again when the VPS does.
          {opens ? ` ${node} stays connected to it, after a restart too.` : ""} It lets in only machines paired with {node}.</p>} />
      {opens && one && <WhichRelay name={one.name} host={one.host} />}
      {opens && <CodeInput value={code} onChange={setCode} disabled={busy} hint={`Six digits. They open ${node}'s own lock for the same time.`} />}
      {old && <p role="alert" className="text-sm">{node}'s gateway is older and stays connected 7 days at most. Pick a time, or upgrade it.</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" tone="primary" disabled={!ready}><Power aria-hidden className="size-icon-s" />{busy ? "Starting the relay" : running ? "Set how long" : "Start the relay"}</Button>
        {onCancel && <Button tone="ghost" disabled={busy} onClick={onCancel}>Cancel</Button>}
      </div>
      {!opens && <p className="text-sm text-ink-2">Starting the relay asks no code. It lets in only machines paired with {node}.</p>}
      <Refused text={problem} />
    </form>
  );
}

export function Stop({ body, id, cuts, at, live, onDone }: { body: RelayBody; id?: string; cuts?: string; at: Away; live: boolean; onDone: () => void }) {
  const [lock, setLock] = useState(false), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const lost = losing(useQueue(), at.device), { node, home } = body;
  const go = async () => {
    setBusy(true);
    const said = await stopRelay(lock, id);
    setBusy(false);
    if (said) setProblem(said.message); else onDone();
  };
  return (
    <div className="rly-in grid gap-2" role="group" aria-label="Stop the relay?">
      <p><b className="font-semibold">Stop the relay?</b> <span className="text-ink-2">{cuts ?? `${home ? "At home nothing changes for this machine." : `This page loses ${node} at once.`} Every other machine away and nodes in other places are cut off too.`} Jobs on {node} go on.</span></p>
      {lost.length > 0 && !(home && cuts) && <p className="text-sm">From this machine this breaks off {lost.join(", ")}.</p>}
      {(live || (home && body.lock?.on)) && (
        <label className="rly-tick"><input type="checkbox" checked={lock} disabled={busy} onChange={(event) => setLock(event.target.checked)} />
          <span>Shut {node}'s lock too{cuts && !home ? ", at every relay this machine uses" : ""} <span className="block text-sm text-ink-2">Starting the relay then brings nothing back until the lock is opened at home.</span></span></label>
      )}
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy} onClick={onDone}>Keep it on</Button>
        <Button tone="danger" disabled={busy} onClick={() => void go()}>{busy ? "Stopping it" : "Stop it now"}</Button>
      </div>
      <Refused text={problem} />
    </div>
  );
}
