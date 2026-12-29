// The node's relay, a row with a switch (M36.2; option B of docs/design-system/m36/relay-on.html, the
// owner's pick): off at once and with no code, on in place under the row (TurnOn), and what is wrong
// said there too. An older gateway cannot be turned on from here: RemotePage leaves this out.
// One relay today; the rows of several come with M36.4.

import { CircleCheck, CircleDashed, Clock, Cloud, Globe, Infinity as Always, KeyRound, Laptop, LoaderCircle, MoreVertical, Plus, RouteOff, Server, Timer, Unplug, type LucideIcon } from "lucide-react";
import { useId, useState } from "react";

import type { Pick } from "../../lib/howLong";
import { rowSays, stopsSooner, type RowLook } from "../../lib/relayRow";
import { hostOf, sortDevices, type RemoteBody } from "../../lib/remote";
import { turnAwayOff } from "../../state/remote";
import { Button, IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu, type MenuItem } from "../../ui/Menu";
import { Panel } from "../../ui/Panel";
import { Switch } from "../../ui/Switch";
import { Refused } from "./CodeField";
import { Command } from "./Command";
import { Note } from "./Note";
import { TurnOn } from "./TurnOn";

const LOOK: Record<RowLook, [LucideIcon, string]> = {
  off: [RouteOff, "text-ink-2"], trying: [LoaderCircle, "animate-spin text-running motion-reduce:animate-none"], timed: [CircleCheck, "text-passed"],
  always: [Always, "text-passed"], lost: [Unplug, "text-warning"], unknown: [CircleDashed, "text-ink-2"] };
const OFFERED = "mulebox.remote.always.offered", MOST = 4;
type Open = { form: "on" | "add"; pick: Pick } | null;

function Uses({ body, node }: { body: RemoteBody; node: string }) {
  const machines: [LucideIcon, string][] = [
    [Server, node], ...sortDevices(body.nodes ?? []).trusted.map((one): [LucideIcon, string] => [Server, one.name]),
    ...sortDevices(body.devices ?? []).trusted.map((one): [LucideIcon, string] => [Laptop, one.name])];
  return (
    <ul className="rly-use" aria-label="Who uses it">
      {machines.slice(0, MOST).map(([Icon, name]) => <li key={name}><Icon aria-hidden className="size-icon-s flex-none" />{name}</li>)}
      {machines.length > MOST && <li>and {machines.length - MOST} more</li>}
    </ul>
  );
}

function Lost({ body, host, node }: { body: RemoteBody; host: string; node: string }) {
  const why = body.service?.last_error;
  return (
    <Note tone="warn" Icon={Unplug}>
      <p><b className="font-semibold">{node} does not reach the relay{why ? ":" : "."}</b> {why && `${why}.`} It tries again by itself, at least once a minute.
        Until it is back, dev machines away cannot reach {node}. Jobs sent at home run as before.</p>
      {body.service?.last_error_kind === "remote.relay_off"
        ? <><p>To start the relay, on a dev machine:</p><Command text="mulebox dashboard open --relay" /></>
        : <><p>To check the VPS, on a dev machine:</p><Command text={`mulebox relay check ${host}`} /></>}
    </Note>
  );
}

function Offer({ node, onYes, onNo }: { node: string; onYes: () => void; onNo: () => void }) {
  return (
    <Note Icon={Always}>
      <p className="text-ink-2"><b className="font-semibold text-ink-1">Keep it always connected?</b> A dev machine you paired then reaches {node} from anywhere without
        turning this on first. It asks one code, now, and stays until you turn it off.</p>
      <div className="flex flex-wrap gap-2"><Button onClick={onYes}>Keep always connected</Button><Button tone="ghost" onClick={onNo}>No, thanks</Button></div>
    </Note>
  );
}

export function RelayPanel({ body, node, now, can }: { body: RemoteBody; node: string; now: number; can: boolean }) {
  const [open, setOpen] = useState<Open>(null), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const [offered, setOffered] = useState(() => localStorage.getItem(OFFERED) !== null);
  const id = useId(), host = hostOf(body.relay), on = Boolean(body.away?.on), always = Boolean(body.away?.always);
  const says = rowSays(body, now), [Icon, tone] = LOOK[says.look], sooner = stopsSooner(body, now), lost = says.look === "lost";
  const answered = () => { localStorage.setItem(OFFERED, "1"); setOffered(true); };
  const form = (next: Open) => { setProblem(null); setOpen(next); if (next?.pick === "always") answered(); };
  const off = async () => {
    setBusy(true); setOpen(null);
    setProblem(await turnAwayOff());
    setBusy(false);
  };
  const items: MenuItem[][] = [[
    ...(on ? [{ id: "time", Icon: Clock, label: always ? "Turn it off after a time" : "Change the time", hint: "How long it stays on, from now. Asks your code.", run: () => form({ form: "on", pick: "3h" }) }] : []),
    ...(always ? [] : [{ id: "always", Icon: Always, label: "Keep always connected", hint: "On until you turn it off, after a restart too. Asks your code.", run: () => form({ form: "on", pick: "always" }) }]),
  ], [{ id: "other", Icon: KeyRound, label: "Use another relay or token", hint: "Its address and home token, in place of these. Asks your code.", run: () => form({ form: "add", pick: "3h" }) }]];
  const turning = open && (
    <div className="rly-in">
      <TurnOn key={`${open.form}-${open.pick}`} host={host} node={node} now={now} first={open.pick} adding={open.form === "add"} on={on && open.form === "on"} onDone={() => setOpen(null)} />
    </div>
  );
  const offer = can && !open && !always && !offered && !lost && !sooner, under = Boolean(open || lost || offer || sooner || problem);
  return (
    <Panel title="Remote access" label="Remote access" icon={<Globe aria-hidden className="size-icon" />} strong
      head={!host && can && !open ? <Button onClick={() => form({ form: "add", pick: "always" })}><Plus aria-hidden className="size-icon-s" />Add a relay</Button> : undefined}>
      <div className="grid gap-3">
        {!host && (turning ?? <p className="max-w-read text-sm text-ink-2">No relay is set for this node yet. A relay is a small program on a VPS you have: it lets a dev machine you paired
          reach {node} away from home, and can read nothing that passes.</p>)}
        {host && (
          <div className={cx("rly-row", under && "open")}>
            <div className="rly-top">
              <Cloud aria-hidden className="size-icon" />
              <b id={id} className="font-mono font-semibold wrap-anywhere">{host}</b>
              <p className="rly-say" role="status"><Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", tone)} />
                <span><b className="font-semibold">{says.word}</b> <span className="num text-ink-2">{says.more}</span></span></p>
              <Uses body={body} node={node} />
              {can && (
                <span className="rly-end">
                  <Switch checked={on || open?.form === "on"} labelledBy={id} disabled={busy} onChange={(next) => (next ? form({ form: "on", pick: "3h" }) : on ? void off() : setOpen(null))} />
                  <ActionMenu label={`Remote access through ${host}`} groups={items}><IconButton small label={`More for ${host}`}><MoreVertical aria-hidden className="size-icon-s" /></IconButton></ActionMenu>
                </span>
              )}
            </div>
            {under && (
              <div className="rly-under">
                {lost && <Lost body={body} host={host} node={node} />}
                {sooner && <Note tone="warn" Icon={Timer}><p><b className="font-semibold">{sooner}</b> How long the relay runs is changed on a dev machine:</p><Command text="mulebox dashboard open --relay" /></Note>}
                {turning}
                {offer && <Offer node={node} onYes={() => form({ form: "on", pick: "always" })} onNo={answered} />}
                <Refused text={problem} />
              </div>
            )}
          </div>
        )}
        {host && <p className="text-sm text-ink-2">{can ? "The switch closes the node's side at once, with no code. Turning it on asks your code." : "This dashboard's controls are off, so it is not switched from here."}</p>}
      </div>
    </Panel>
  );
}
