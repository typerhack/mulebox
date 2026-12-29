// The relay's switch on a dev machine's own page (M36.2; design.md, The relay, switched from the dev
// machine): it works while the relay is off and the node out of reach, as this machine starts it over its
// user's own ssh to the VPS. Starting asks no code, as nobody could check one then; at home the node's
// lock is opened with it, which does.

import { CircleCheck, CircleDashed, Cloud, Lock as LockIcon, Power, RouteOff, TriangleAlert, type LucideIcon } from "lucide-react";
import { useEffect, useState } from "react";

import type { Away } from "../../lib/away";
import type { Pick } from "../../lib/howLong";
import { losing, NODE_WAIT_S, relaySays, silentSays, type Says } from "../../lib/relayWords";
import { when } from "../../lib/remote";
import { useStore } from "../../lib/store";
import { connStore, useQueue } from "../../state/live";
import { startRelay, stopRelay, useRelay, type Lock, type RelayBody } from "../../state/relaySwitch";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { Panel } from "../../ui/Panel";
import { CodeInput } from "../password/Fields";
import { codeReady, Refused } from "../remote/CodeField";
import { Command } from "../remote/Command";
import { HowLong, useHowLong } from "../remote/HowLong";
import { Note } from "../remote/Note";
import { Steps } from "../remote/Steps";

const LOOK: Record<Says["look"], [LucideIcon, string]> = { on: [CircleCheck, "text-passed"], off: [RouteOff, "text-ink-2"], unknown: [CircleDashed, "text-ink-2"] };
const PICKS: Pick[] = ["3h", "8h", "12h", "own", "always"];

function Start({ body, now, onStarted, onCancel }: { body: RelayBody; now: number; onStarted: () => void; onCancel?: () => void }) {
  const how = useHowLong("8h"), [code, setCode] = useState(""), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const { node, lock } = body, running = body.relay.state === "on";
  const opens = body.home && lock !== null && !lock.always, old = opens && how.pick === "always" && !lock.can_always;
  const go = async () => {
    setBusy(true); setProblem(null);
    const said = await startRelay(how.length!, opens ? code : "");
    setBusy(false); setCode("");
    if (said) setProblem(said.message); else onStarted();
  };
  const ready = Boolean(how.length) && !busy && !old && (!opens || codeReady(code));
  return (
    <form className="grid gap-3" aria-label="Start the relay" onSubmit={(event) => { event.preventDefault(); if (ready) void go(); }}>
      <HowLong how={how} picks={PICKS} now={now} disabled={busy} always={
        <p className="text-ink-2"><b className="font-semibold text-ink-1">Until you turn it off.</b> The relay runs until it is stopped here or on its VPS, and starts again when the VPS does.
          {opens ? ` ${node} stays connected to it, after a restart too.` : ""} It lets in only machines paired with {node}.</p>} />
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

function Stop({ body, at, live, onDone }: { body: RelayBody; at: Away; live: boolean; onDone: () => void }) {
  const [lock, setLock] = useState(false), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const lost = losing(useQueue(), at.device), { node, home } = body;
  const go = async () => {
    setBusy(true);
    const said = await stopRelay(lock);
    setBusy(false);
    if (said) setProblem(said.message); else onDone();
  };
  return (
    <div className="rly-in grid gap-2" role="group" aria-label="Stop the relay?">
      <p><b className="font-semibold">Stop the relay?</b> <span className="text-ink-2">{home ? "At home nothing changes for this machine." : `This page loses ${node} at once.`} Every other machine away and nodes in other places are cut off too. Jobs on {node} go on.</span></p>
      {lost.length > 0 && <p className="text-sm">From this machine this breaks off {lost.join(", ")}.</p>}
      {(live || (home && body.lock?.on)) && (
        <label className="rly-tick"><input type="checkbox" checked={lock} disabled={busy} onChange={(event) => setLock(event.target.checked)} />
          <span>Shut {node}'s lock too <span className="block text-sm text-ink-2">Starting the relay then brings nothing back until the lock is opened at home.</span></span></label>
      )}
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy} onClick={onDone}>Keep it on</Button>
        <Button tone="danger" disabled={busy} onClick={() => void go()}>{busy ? "Stopping it" : "Stop it now"}</Button>
      </div>
      <Refused text={problem} />
    </div>
  );
}

const lockWords = (lock: Lock, node: string, now: number) => (!lock.on ? `${node}'s own lock is shut, so nobody gets in from away.`
  : `${node}'s own lock is open ${lock.always || !lock.until ? "until it is turned off" : `until ${when(lock.until, now)}`}, and it is ${lock.connected ? "connected to the relay" : "not connected to the relay"}.`);

export function RelaySwitch({ at, now }: { at: Away; now: number }) {
  const { body, problem } = useRelay(), conn = useStore(connStore).state, live = conn === "live";
  const [open, setOpen] = useState<"start" | "stop" | null>(null), [started, setStarted] = useState<number | null>(null);
  useEffect(() => { if (live) setStarted(null); }, [live]);
  const panel = (children: React.ReactNode) => <Panel title="Relay" label="Relay" icon={<Cloud aria-hidden className="size-icon" />} strong><div className="grid gap-3">{children}</div></Panel>;
  if (!body) return panel(problem ? <Refused text={problem} /> : <p className="text-sm text-ink-2">Asking the relay's VPS.</p>);
  const says = relaySays(body, now), [Icon, tone] = LOOK[says.look], { state } = body.relay;
  const waited = started === null ? null : now - started, coming = waited !== null && waited < NODE_WAIT_S && !live && !body.home && state !== "off";
  const silent = coming || conn !== "lost" ? null : silentSays(body, live);
  const form = open === "start" || (state !== "on" && body.vps && open !== "stop");
  return panel(
    <>
      {silent && <Note tone="warn" Icon={TriangleAlert}><p><b className="font-semibold">{silent.head}</b> {silent.rest}</p></Note>}
      {!body.vps && <div className="grid justify-items-start gap-2 text-sm"><p>To start and stop the relay from here, tell this machine once, in a terminal, which VPS it runs on:</p><Command text="mulebox away status --vps <its ssh name>" /></div>}
      {!(silent && state === "off") && <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="rly-say"><Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", tone)} /><span><b className="font-semibold">{says.word}</b> <span className="num text-ink-2">{says.more}</span></span></p>
        {state === "on" && !open && <span className="flex flex-wrap gap-2"><Button onClick={() => setOpen("start")}>Change how long</Button><Button tone="danger" onClick={() => { setStarted(null); setOpen("stop"); }}>Stop the relay</Button></span>}
      </div>}
      {body.lock && <p className="flex items-start gap-2 text-sm text-ink-2"><LockIcon aria-hidden className="mt-hair size-icon-s flex-none" />{lockWords(body.lock, body.node, now)}</p>}
      {coming && <Steps steps={[{ word: "The relay runs", state: "done" }, { word: `Waiting for ${body.node}, about a minute`, state: "now" }, { word: "Connected", state: "later" }]} />}
      {form && <div className="rly-in"><Start body={body} now={now} onStarted={() => { setOpen(null); setStarted(Date.now() / 1000); }} onCancel={state === "on" ? () => setOpen(null) : undefined} /></div>}
      {open === "stop" && <Stop body={body} at={at} live={live} onDone={() => setOpen(null)} />}
      {problem && <Refused text={`Not asked again, so this may be old: ${problem}`} />}
    </>,
  );
}
