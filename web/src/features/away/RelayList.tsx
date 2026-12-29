// Several relays on a dev machine's own page (M36.4): a row each, those this machine uses first, started and
// stopped one by one. Which VPS a relay runs on is known here once it was named in a terminal, for each.

import { Cloud, Lock as LockIcon, Power } from "lucide-react";
import { useState } from "react";

import type { Away } from "../../lib/away";
import { cutsOff, relaySays } from "../../lib/relayWords";
import type { OwnRelay, RelayBody } from "../../state/relaySwitch";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { Command } from "../remote/Command";
import { LOOK, lockWords } from "./looks";
import { Start, Stop } from "./RelayForms";

const USE = { own: "This machine's relay", backup: "This machine's backup" };

interface Props { body: RelayBody; relays: OwnRelay[]; at: Away; live: boolean; now: number; onStarted: () => void }

function Row({ body, relays, relay, at, live, now, onStarted }: Props & { relay: OwnRelay }) {
  const [open, setOpen] = useState<"start" | "stop" | null>(null);
  const one: RelayBody = { ...body, relays, vps: relay.vps, relay: relay.relay, lock: relay.lock }, { state } = relay.relay;
  const says = relaySays(one, now), [Icon, tone] = LOOK[says.look], under = open !== null || !relay.vps;
  return (
    <div className={cx("rly-row", under && "open")} role="group" aria-label={relay.name}>
      <div className="rly-top rly-mine">
        <Cloud aria-hidden className="size-icon" />
        <span className="grid min-w-0"><b className="font-semibold wrap-anywhere">{relay.name}</b>{relay.use && <span className="text-sm text-ink-2">{USE[relay.use]}</span>}</span>
        <p className="rly-say" role="status"><Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", tone)} />
          <span><b className="font-semibold">{says.word}</b> {relay.vps && <span className="num text-ink-2">{says.more}</span>}</span></p>
        {relay.vps && !open && (
          <span className="rly-acts">
            {state === "on" ? <><Button onClick={() => setOpen("start")}>Change how long</Button><Button tone="danger" onClick={() => setOpen("stop")}>Stop</Button></>
              : <Button onClick={() => setOpen("start")}><Power aria-hidden className="size-icon-s" />Start</Button>}
          </span>
        )}
        {relay.lock && <p className="rly-lock flex items-start gap-2 text-sm text-ink-2"><LockIcon aria-hidden className="mt-hair size-icon-s flex-none" />{lockWords(relay.lock, body.node, now, true)}</p>}
      </div>
      {under && (
        <div className="rly-under">
          {!relay.vps && <div className="grid min-w-0 grid-cols-1 gap-2 text-sm"><p>To start and stop it from here, tell this machine once, in a terminal, which VPS it runs on:</p>
            <Command text={`mulebox away status --relay ${relay.name} --vps <its ssh name>`} /></div>}
          {open === "start" && <div className="rly-in"><Start body={one} id={relay.id} now={now} onStarted={() => { setOpen(null); if (relay.use) onStarted(); }} onCancel={() => setOpen(null)} /></div>}
          {open === "stop" && <Stop body={one} id={relay.id} cuts={cutsOff({ ...body, relays }, relay)} at={at} live={live} onDone={() => setOpen(null)} />}
        </div>
      )}
    </div>
  );
}

export const RelayList = (props: Props) => <div className="rly-list">{props.relays.map((relay) => <Row key={relay.id} {...props} relay={relay} />)}</div>;
