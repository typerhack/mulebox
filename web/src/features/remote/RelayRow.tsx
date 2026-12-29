// One relay of the node, a row with a switch (M36.2, M36.4; option B of docs/design-system/m36/relay-on.html,
// the owner's pick): off at once and with no code, on in place under the row (TurnOn), and what is wrong said
// there too. Its rare acts are behind the three dots; those that need the list of relays are RelayPanel's.

import { CircleCheck, CircleDashed, Clock, Cloud, Infinity as Always, KeyRound, Laptop, LifeBuoy, LoaderCircle, MoreVertical, Pencil, RouteOff, Server, Siren, Timer, Trash2, Unplug, Users, type LucideIcon } from "lucide-react";
import { useId, useState } from "react";

import { dayTime, plural } from "../../lib/format";
import type { Pick } from "../../lib/howLong";
import { rowSays, stopsSooner, type RowLook } from "../../lib/relayRow";
import { backupUsers, bodyOf, ownUsers, type RelayRow as Relay } from "../../lib/relays";
import type { RemoteBody } from "../../lib/remote";
import { removeRelay, renameRelay, turnAwayOff } from "../../state/remote";
import { Button, IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu, type MenuItem } from "../../ui/Menu";
import { Switch } from "../../ui/Switch";
import { Refused } from "./CodeField";
import { Command } from "./Command";
import { DecoyForm } from "./DecoyForm";
import { Note } from "./Note";
import { TextField } from "./TextField";
import { TurnOn } from "./TurnOn";

const LOOK: Record<RowLook, [LucideIcon, string]> = {
  off: [RouteOff, "text-ink-2"], trying: [LoaderCircle, "animate-spin text-running motion-reduce:animate-none"], timed: [CircleCheck, "text-passed"],
  always: [Always, "text-passed"], lost: [Unplug, "text-warning"], unknown: [CircleDashed, "text-ink-2"] };
const UNREAD = { look: "lost" as const, word: "Shut", more: "The node cannot read its files." };
// Its lock could not be written (the gateway's always.rs, `settle_all`): tried again every few seconds, and nothing
// that is written, as removing and adding it is, works until then.
const UNWRITTEN = { ...UNREAD, more: "The node cannot write its lock." }, unwritten = (why: string) => why.startsWith("its lock could not be set");
const OFFERED = "mulebox.remote.always.offered", MOST = 4;
type Open = { form: "on"; pick: Pick } | { form: "other" | "name" | "decoy" } | null;

function Uses({ relay, node, alone }: { relay: Relay; node: string; alone: boolean }) {
  const icon = (role: string) => (role === "node" ? Server : Laptop), backup = backupUsers(relay);
  const machines: [LucideIcon, string][] = [...(alone ? [[Server, node] as [LucideIcon, string]] : []),
    ...ownUsers(relay).map((one): [LucideIcon, string] => [icon(one.role), one.name])];
  return (
    <ul className="rly-use" aria-label="Who uses it">
      {machines.slice(0, MOST).map(([Icon, name]) => <li key={name}><Icon aria-hidden className="size-icon-s flex-none" />{name}</li>)}
      {machines.length > MOST && <li>and {machines.length - MOST} more</li>}
      {backup.length > 0 && <li><LifeBuoy aria-hidden className="size-icon-s flex-none" />Backup for {backup.length > 2 ? `${backup.length} machines` : backup.map((one) => one.name).join(" and ")}</li>}
      {!machines.length && !backup.length && <li className="text-ink-2">No machine uses it yet</li>}
    </ul>
  );
}

function Lost({ body, host, node, alone }: { body: RemoteBody; host: string; node: string; alone: boolean }) {
  const why = body.service?.last_error;
  return (
    <Note tone="warn" Icon={Unplug}>
      <p><b className="font-semibold">{node} does not reach the relay{why ? ":" : "."}</b> {why && `${why}.`} It tries again by itself, at least once a minute.
        Until it is back, dev machines away {alone ? "cannot reach" : "that have no backup cannot reach"} {node}. Jobs sent at home run as before.</p>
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

function Rename({ relay, onDone }: { relay: Relay; onDone: () => void }) {
  const [name, setName] = useState(relay.named ? relay.name : ""), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    const refused = await renameRelay(relay.id!, name.trim());
    setBusy(false); setProblem(refused);
    if (!refused) onDone();
  };
  return (
    <form className="grid gap-3" aria-label={`Rename ${relay.name}`} onSubmit={(event) => { event.preventDefault(); if (!busy) void go(); }}>
      <TextField label="A name of your own" value={name} onChange={setName} hint={`Letters, digits, dots and dashes. Left empty, it is called ${relay.host ?? "by its address"}.`} />
      <div className="flex flex-wrap gap-2"><Button type="submit" tone="primary" disabled={busy}>Rename</Button><Button tone="ghost" onClick={onDone}>Cancel</Button></div>
      <Refused text={problem} />
    </form>
  );
}

const watched = ({ decoy }: Relay) => (!decoy ? "A decoy token on its VPS tells you when somebody uses it."
  : decoy.lost ? "It had an alarm and is no longer watched: give the hash again."
  : decoy.refused ? "Set, but not in use: the relay does not take it."
  : decoy.listed === false ? "Set, but not in use: the relay is off." : "On: you are told when the decoy token on its VPS is used.");

interface Props { body: RemoteBody; relay: Relay; node: string; now: number; can: boolean; alone: boolean; busy: boolean; onUses?: () => void }

// `busy`: a form is open under the list. `onUses` opens who uses which, with several.
export function RelayRow({ body: whole, relay, node, now, can, alone, busy: elsewhere, onUses }: Props) {
  const [open, setOpen] = useState<Open>(null), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const [offered, setOffered] = useState(() => localStorage.getItem(OFFERED) !== null);
  const body = bodyOf(whole, relay), id = useId(), on = Boolean(relay.away.on), always = Boolean(relay.away.always), knows = relay.id !== null;
  const broken = relay.broken ?? null, says = broken ? unwritten(broken) ? UNWRITTEN : UNREAD : rowSays(body, now), [Icon, tone] = LOOK[says.look], sooner = stopsSooner(body, now), lost = says.look === "lost";
  const answered = () => { localStorage.setItem(OFFERED, "1"); setOffered(true); };
  const form = (next: Open) => { setProblem(null); setOpen(next); if (next?.form === "on" && next.pick === "always") answered(); };
  const off = async () => {
    setBusy(true); setOpen(null);
    setProblem(await turnAwayOff(relay.id));
    setBusy(false);
  };
  const remove = async () => { const refused = await removeRelay(relay.id!); if (refused) throw new Error(refused); };
  const users = relay.users.length;
  const gone: MenuItem = { id: "remove", Icon: Trash2, label: "Remove this relay", hint: "Its address and home token, here on the node.", doing: "Removing it", danger: true, run: remove,
    ask: { words: `Remove ${relay.name}? ${node} leaves it at once and forgets its token. ${users ? `${users === 1 ? "One machine uses" : `${users} machines use`} it and must be given another.` : "No machine uses it."} The relay on its VPS stays as it is.`, keep: "Keep it", go: "Remove it" } };
  const items: MenuItem[][] = broken ? [[gone]] : [[
    ...(on ? [{ id: "time", Icon: Clock, label: always ? "Turn it off after a time" : "Change the time", hint: "How long it stays on, from now. Asks your code.", run: () => form({ form: "on", pick: "3h" }) }] : []),
    ...(always ? [] : [{ id: "always", Icon: Always, label: "Keep always connected", hint: "On until you turn it off, after a restart too. Asks your code.", run: () => form({ form: "on", pick: "always" }) }]),
  ], onUses ? [{ id: "uses", Icon: Users, label: "Who uses it", hint: "Each machine's relay and its backup.", run: onUses }] : [],
  knows ? [
    { id: "name", Icon: Pencil, label: "Rename", hint: "A name of your own, in place of its address.", run: () => form({ form: "name" }) },
    ...(relay.decoy === undefined ? [] : [{ id: "decoy", Icon: Siren, label: "Watch for a break-in", hint: watched(relay), run: () => form({ form: "decoy" }) }]),
    gone,
  ] : [{ id: "other", Icon: KeyRound, label: "Use another relay or token", hint: "Its address and home token, in place of these. Asks your code.", run: () => form({ form: "other" }) }]];
  const turning = open && (
    <div className="rly-in">
      {open.form === "name" ? <Rename relay={relay} onDone={() => setOpen(null)} />
        : open.form === "decoy" ? <DecoyForm relay={relay} onDone={() => setOpen(null)} />
        : <TurnOn key={open.form === "on" ? open.pick : "other"} host={alone ? relay.host ?? relay.name : relay.name} relay={relay.id} url={relay.url} among={alone ? undefined : relay} node={node} now={now} first={open.form === "on" ? open.pick : "3h"}
            adding={open.form === "other"} sealed={whole.sealed} own={whole.protected === false} on={on && open.form === "on"} onDone={() => setOpen(null)} />}
    </div>
  );
  const offer = can && alone && !elsewhere && !open && !always && !offered && !lost && !sooner, under = Boolean(open || lost || offer || sooner || problem);
  const named = relay.named || !alone;
  return (
    <div className={cx("rly-row", under && "open")}>
      <div className="rly-top">
        <Cloud aria-hidden className="size-icon" />
        <span className="grid min-w-0"><b id={id} className={cx("font-semibold wrap-anywhere", !relay.named && "font-mono")}>{relay.name}</b>
          {named && relay.host && relay.host !== relay.name && <span className="font-mono text-sm text-ink-2 wrap-anywhere">{relay.host}</span>}
          {Boolean(relay.decoy?.total) && <span className="text-sm text-ink-2">Decoy used {relay.decoy!.total === 1 ? "once" : plural(relay.decoy!.total!, "time")}{relay.decoy!.last ? `, last ${dayTime(relay.decoy!.last, now)}` : ""}</span>}</span>
        <p className="rly-say" role="status"><Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", tone)} />
          <span><b className="font-semibold">{says.word}</b> <span className="num text-ink-2">{says.more}</span></span></p>
        <Uses relay={relay} node={node} alone={alone} />
        {can && (
          <span className="rly-end">
            <Switch checked={on || open?.form === "on"} labelledBy={id} disabled={busy || broken !== null} onChange={(next) => (next ? form({ form: "on", pick: "3h" }) : on ? void off() : setOpen(null))} />
            <ActionMenu label={`Remote access through ${relay.name}`} groups={items}><IconButton small label={`More for ${relay.name}`}><MoreVertical aria-hidden className="size-icon-s" /></IconButton></ActionMenu>
          </span>
        )}
      </div>
      {under && (
        <div className="rly-under">
          {broken && (
            <Note tone="warn" Icon={Unplug}>
              <p><b className="font-semibold">Nobody comes in through this relay.</b> {unwritten(broken)
                ? <>On {node} <span className="wrap-anywhere">{broken}</span>. The other relays go on. Free space on {node}'s disk, or let the gateway's user write in the relay's folder. {node} tries again every few seconds, and the lock is then as it was last set.</>
                : <>{node} cannot read its files: <span className="wrap-anywhere">{broken}</span>. The other relays go on. Remove it, then add it again with a new home token.</>}</p>
            </Note>
          )}
          {lost && !broken && <Lost body={body} host={relay.host ?? relay.name} node={node} alone={alone} />}
          {sooner && <Note tone="warn" Icon={Timer}><p><b className="font-semibold">{sooner}</b> How long the relay runs is changed on a dev machine:</p><Command text="mulebox dashboard open --relay" /></Note>}
          {turning}
          {offer && <Offer node={node} onYes={() => form({ form: "on", pick: "always" })} onNo={answered} />}
          <Refused text={problem} />
        </div>
      )}
    </div>
  );
}
