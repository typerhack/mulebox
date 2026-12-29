// The relay's switch on a dev machine's own page (M36.2; design.md, The relay, switched from the dev
// machine): it works while the relay is off and the node out of reach, as this machine starts it over its
// user's own ssh to the VPS. Starting asks no code, as nobody could check one then; at home the node's
// lock is opened with it, which does. With several relays each is a row of its own (RelayList, M36.4).

import { Cloud, Lock as LockIcon, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";

import type { Away } from "../../lib/away";
import { NODE_WAIT_S, relaySays, silentSays } from "../../lib/relayWords";
import { useStore } from "../../lib/store";
import { connStore } from "../../state/live";
import { useRelay } from "../../state/relaySwitch";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { Panel } from "../../ui/Panel";
import { Refused } from "../remote/CodeField";
import { Command } from "../remote/Command";
import { Note } from "../remote/Note";
import { Steps } from "../remote/Steps";
import { LOOK, lockWords } from "./looks";
import { RelayList } from "./RelayList";
import { Start, Stop } from "./RelayForms";

export function RelaySwitch({ at, now }: { at: Away; now: number }) {
  const { body, problem } = useRelay(), conn = useStore(connStore).state, live = conn === "live";
  const [open, setOpen] = useState<"start" | "stop" | null>(null), [started, setStarted] = useState<number | null>(null);
  useEffect(() => { if (live) setStarted(null); }, [live]);
  const panel = (children: React.ReactNode) => <Panel title={body?.relays ? "Relays" : "Relay"} label={body?.relays ? "Relays" : "Relay"} icon={<Cloud aria-hidden className="size-icon" />} strong><div className="grid gap-3">{children}</div></Panel>;
  if (!body) return panel(problem ? <Refused text={problem} /> : <p className="text-sm text-ink-2">Asking the relay's VPS.</p>);
  const says = relaySays(body, now), [Icon, tone] = LOOK[says.look], { state } = body.relay;
  const waited = started === null ? null : now - started, coming = waited !== null && waited < NODE_WAIT_S && !live && !body.home && state !== "off";
  const silent = coming || conn !== "lost" ? null : silentSays(body, live);
  const steps = coming && <Steps steps={[{ word: "The relay runs", state: "done" }, { word: `Waiting for ${body.node}, about a minute`, state: "now" }, { word: "Connected", state: "later" }]} />;
  if (body.relays) {
    return panel(
      <>
        {silent && <Note tone="warn" Icon={TriangleAlert}><p><b className="font-semibold">{silent.head}</b> {silent.rest}</p></Note>}
        {steps}
        <RelayList body={body} relays={body.relays} at={at} live={live} now={now} onStarted={() => setStarted(Date.now() / 1000)} />
        {problem && <Refused text={`Not asked again, so this may be old: ${problem}`} />}
      </>,
    );
  }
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
      {steps}
      {form && <div className="rly-in"><Start body={body} now={now} onStarted={() => { setOpen(null); setStarted(Date.now() / 1000); }} onCancel={state === "on" ? () => setOpen(null) : undefined} /></div>}
      {open === "stop" && <Stop body={body} at={at} live={live} onDone={() => setOpen(null)} />}
      {problem && <Refused text={`Not asked again, so this may be old: ${problem}`} />}
    </>,
  );
}
