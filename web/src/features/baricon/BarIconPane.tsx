// The Bar icon category of Settings (M31.6; docs/design-system/m31/settings-icon.html, option A, the
// owner's pick): a row for each machine, always in the same place, with where its icon stands and
// under it the one command that changes that, named with the machine to run it on. The node that
// serves the page has switches in its row, as only its icon is within the page's reach.

import { Bot, ChevronRight, CircleDashed, CircleOff, CircleQuestionMark, Eye, EyeOff, House, Laptop, PanelTop, Server, type LucideIcon } from "lucide-react";
import { useId } from "react";

import { ASK_AGENT, COUNT_NAME, COUNT_SAYS, INSTALL, STATE_NAME, fix, isOn, type BarIconBody, type IconRow, type IconState } from "../../lib/barIcon";
import { ago } from "../../lib/format";
import { switchHere, useBarIcon, type Switch as What } from "../../state/barIcon";
import { CopyButton } from "../../ui/Copy";
import { cx } from "../../ui/cx";
import { Switch } from "../../ui/Switch";

const ICONS: Record<IconState, LucideIcon> = { on: Eye, "until-login": EyeOff, "for-good": EyeOff, none: CircleDashed, stopped: CircleOff, unknown: CircleQuestionMark };
const OS = { linux: "Linux", macos: "macOS" };

function Command({ says, command, on }: { says: string; command: string; on: string }) {
  return (
    <div className="bi-need">
      <span className="text-sm font-medium">{says}</span>
      <span className="pw-command"><code>{command}</code><CopyButton text={command} label={`Copy the command to run on ${on}`} /></span>
    </div>
  );
}

function Toggle({ what, label, on, disabled }: { what: What; label: string; on: boolean; disabled: boolean }) {
  const id = useId();
  return (
    <div className="bi-toggle">
      <span id={id}>{label}</span>
      <Switch labelledBy={id} checked={on} disabled={disabled} onChange={(next) => void switchHere(what, next)} />
    </div>
  );
}

function Here({ row }: { row: IconRow }) {
  const { busy, refused } = useBarIcon(), own = refused && refused.what !== "show_count" ? refused.text : null;
  const says = busy?.what === "icon" ? (busy.on ? "Putting it in the bar. The first time takes a little longer, as its program is fetched." : "Taking it out of the bar.")
    : row.state === "on" ? (row.notify === null ? null : "Notifications tell of a failed job and of an agent's question.")
    : row.state === "none" ? `Switching it on installs it on ${row.name}'s own desktop.`
    : row.state === "stopped" ? "Its program stopped by itself. Switch it on to start it again."
    : row.state === "until-login" ? "It comes back by itself at the next login, or with the switch." : "It stays away until it is switched on.";
  return (
    <>
      {says && <p role={busy ? "status" : undefined} className="text-sm text-ink-2">{says}</p>}
      {own && <p role="alert" className="text-sm font-medium">{own}</p>}
    </>
  );
}

function Row({ row, body }: { row: IconRow; body: BarIconBody }) {
  const { busy } = useBarIcon();
  const Icon = ICONS[row.state], Machine = row.node ? Server : Laptop, switched = row.here && body.editable;
  const notes = row.state !== "on" ? "" : row.os === "macos" ? ", no notifications on a Mac yet" : row.notify === null ? "" : `, notifications ${row.notify ? "on" : "off"}`;
  const kind = [row.here ? null : row.node ? "Node" : "Dev machine", row.os && OS[row.os]].filter(Boolean).join(", ");
  const heard = ago(row.seen_at, body.now);
  return (
    <li className="bi-row">
      <Machine aria-hidden className="size-icon text-ink-2" />
      <div className="bi-main">
        <p className="flex flex-wrap items-baseline gap-x-2">
          <b className="font-semibold wrap-anywhere">{row.name}</b>
          {row.here && <span className="inline-flex items-center gap-1 self-center text-sm font-medium"><House aria-hidden className="size-icon-s" />This node, serves the dashboard</span>}
          <span className="text-sm text-ink-2">{kind}{row.here ? "" : `${kind ? ". " : ""}Last heard ${heard === "now" ? "just now" : heard}`}</span>
        </p>
        <p className={cx("bi-state", isOn(row) && "on")}><Icon aria-hidden className="size-icon-s" /><span>{STATE_NAME[row.state]}{notes}</span></p>
        {row.notes?.map((note) => <p key={note} className="text-sm">{note}</p>)}
        {switched ? <Here row={row} /> : isOn(row) ? (
          <details className="bi-more">
            <summary><ChevronRight aria-hidden className="size-icon-s" />{row.notify === null ? "Hide it" : "Hide it or change notifications"}</summary>
            <Command {...fix(row)} on={row.name} />
            {row.notify !== null && <Command says={`Notifications ${row.notify ? "off" : "on"}, on ${row.name} run`} command={`mulebox tray notify ${row.notify ? "off" : "on"}`} on={row.name} />}
          </details>
        ) : <Command {...fix(row)} on={row.name} />}
      </div>
      {switched && (
        <div className="bi-ctl">
          <Toggle what="icon" label="Show the icon" on={busy?.what === "icon" ? busy.on : isOn(row)} disabled={busy !== null} />
          {isOn(row) && row.notify !== null && <Toggle what="notify" label="Notifications" on={busy?.what === "notify" ? busy.on : row.notify} disabled={busy !== null} />}
        </div>
      )}
    </li>
  );
}

// The box on top: with the icon nowhere, what to do about it in full.
function Lead({ body }: { body: BarIconBody }) {
  const rows = body.machines, on = rows.filter(isOn).length, here = body.editable && rows.find((row) => row.here);
  const none = rows.every((row) => row.state === "none"), sure = rows.every((row) => row.state !== "unknown");
  const hidden = rows.every((row) => row.state === "until-login" || row.state === "for-good");
  const head = !rows.length ? "No machine with a desktop heard yet."
    : none ? "The icon is not installed on any machine." : hidden ? "The icon is hidden everywhere." : !on ? (sure ? "The icon is in no bar right now." : "The icon is in no bar that mulebox knows of.")
    : on < rows.length ? `In the bar on ${on} of ${rows.length} machines.` : rows.length === 1 ? `In the bar on ${rows[0].name}.` : `In the bar on all ${on} machines.`;
  return (
    <div className="pw-state">
      <PanelTop aria-hidden className={cx("size-icon", !on && "text-ink-2")} />
      <p>
        <b className="font-semibold">{head}</b>{" "}
        <span className="text-ink-2">
          {!rows.length ? <>A dev machine is listed after its next mulebox command. To have the icon there, run <code>{INSTALL}</code> on it.</>
            : none ? <>To have it, {here ? `switch it on for ${here.name} here, ` : ""}run <code>{INSTALL}</code> on a machine yourself, or ask your coding agent there to install it.</>
            : on < rows.length ? "Each machine below says what it needs." : "Each can hide its own from the icon's menu."}
        </span>
      </p>
    </div>
  );
}

// One setting for the whole mulebox, so this switch reaches the icon of every machine.
function Count({ body }: { body: BarIconBody }) {
  const { busy, refused } = useBarIcon(), id = useId();
  return (
    <div className="pw-state">
      <p>
        <b id={id} className="font-semibold">{COUNT_NAME}</b><br /><span id={`${id}-d`} className="text-sm text-ink-2">{COUNT_SAYS}</span>
        {refused?.what === "show_count" && <span role="alert" className="block text-sm font-medium">{refused.text}</span>}
      </p>
      <Switch labelledBy={id} describedBy={`${id}-d`} checked={busy?.what === "show_count" ? busy.on : body.show_count}
        disabled={!body.editable || busy !== null} onChange={(next) => void switchHere("show_count", next)} />
    </div>
  );
}

const Agent = ({ all }: { all: boolean }) => (all ? (
  <p className="pw-note text-ink-2"><Bot aria-hidden className="size-icon-s" /><span>A coding agent on a machine can do the same: ask it to hide or show the mulebox icon.</span></p>
) : (
  <div className="bi-agent">
    <Bot aria-hidden className="size-icon" />
    <div className="bi-need">
      <p><b className="font-semibold">Or ask your coding agent on that machine.</b> <span className="text-ink-2">It runs the same command for you. Give it this:</span></p>
      <span className="pw-command"><q>{ASK_AGENT}</q><CopyButton text={ASK_AGENT} label="Copy the sentence" /></span>
    </div>
  </div>
));

export function BarIconSays() {
  const { body } = useBarIcon(), here = body?.editable ? body.machines.find((row) => row.here) : undefined;
  return <>mulebox's icon in a desktop's bar shows the queue without the dashboard open: idle, running, needs you, or out of reach. Optional, one for each machine. {here
    ? `This page is served by ${here.name}, so it switches that icon at once; any other machine takes one command, run there.` : "Each machine takes one command, run there."}</>;
}

export function BarIconPane() {
  const { body, problem } = useBarIcon();
  if (!body) return problem ? <p role="alert" className="font-medium">{problem}</p> : <p role="status" className="text-ink-2">Reading</p>;
  return (
    <>
      <Lead body={body} />
      <Count body={body} />
      {body.machines.length > 0 && <ul className="pw-acts">{body.machines.map((row) => <Row key={row.name} row={row} body={body} />)}</ul>}
      <Agent all={body.machines.length > 0 && body.machines.every(isOn)} />
    </>
  );
}
