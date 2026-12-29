// The lines board (M27.11; A of docs/design-system/m27/route-map.html, the owner's pick): each
// machine away in a row with a line of its own into the relay, under the switch that lets it in;
// one link from the relay to home; home a closed box. The words are lib/remoteBoard.ts's. In a
// narrow panel the lines end in the relay as a slim rail, and its words, the link and home follow.

import { ArrowLeft, ArrowRight, Check, CircleDashed, Cloud, Download, House, Laptop, Lock, Minus, Server, TriangleAlert, Unplug, Upload, type LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { hostOf, relayLink, type LinkLook, type RemoteBody } from "../../lib/remote";
import { canTurnOn } from "../../lib/relayRow";
import { relaysOf, several } from "../../lib/relays";
import { bothWays, devicesGroup, fold, homeFlow, homeNodes, homeSays, nodesGroup, type BoardRow, type Flow, type Group, type RowState } from "../../lib/remoteBoard";
import type { Machine } from "../../lib/types";
import { useQueue } from "../../state/live";
import { WithCode } from "../../ui/Code";
import { Command } from "./Command";
import { AwayState, AwaySwitch, NodesSwitch } from "./LineSwitch";

const ICON: Record<RowState, LucideIcon> = { move: Check, up: Check, off: Minus, unknown: CircleDashed, warn: TriangleAlert };
const LINK: Record<LinkLook, RowState> = { on: "up", down: "warn", idle: "off", trying: "unknown" };
const LOOK: Partial<Record<RowState, string>> = { off: "off", unknown: "off", warn: "warn" };

function State({ state, word, icon }: { state: RowState; word: string; icon?: LucideIcon }) {
  const Icon = icon ?? ICON[state];
  return <span className="lb-st" data-st={state}><Icon aria-hidden className="status-icon size-icon-s" />{word}</span>;
}

// One line of the picture: solid, dashed, or amber and dashed; beads while bytes move, or with
// reduced motion a thicker line with an arrow. The words beside it say the same.
function Line({ state, flow, down }: { state: RowState; flow?: Flow; down?: boolean }) {
  const Arrow = flow === "away" ? ArrowLeft : ArrowRight;
  return (
    <span aria-hidden className={down ? "lb-ln lb-down" : "lb-ln"} data-look={LOOK[state]} data-flow={flow}>
      <i />{flow && <Arrow className="size-icon-s" />}
    </span>
  );
}

function Row({ row, onEach }: { row: BoardRow; onEach: () => void }) {
  const Kind = row.kind === "device" ? Laptop : Server, folded = row.names.length > 1;
  return (
    <li className="lb-row">
      <div className="lb-t">
        <span className="lb-name"><Kind aria-hidden className="size-icon-s flex-none" />{row.names.join(", ")}</span>
        <State state={row.state} word={row.word} icon={row.state !== "move" ? undefined : row.icon === "down" ? Download : Upload} />
        {row.job && <a href={row.job.href} className="font-medium text-ink-1 underline">{row.job.label}</a>}
        {row.more && <span>{row.more}</span>}
        {row.bytes && <span className="lb-bytes num">{row.bytes}</span>}
        {folded && row.word !== "Not let in" && row.word !== "Not connected" && <button type="button" className="font-medium text-ink-1 underline" onClick={onEach}>Show each</button>}
      </div>
      <Line state={row.state} flow={row.flow} />
    </li>
  );
}

function Rows({ title, group, control }: { title: string; group: Group; control: ReactNode }) {
  const [each, setEach] = useState(false);
  const rows = each ? group.rows : fold(group.rows);
  return (
    <section className="lb-grp" aria-label={title}>
      <header><h3>{title}</h3>{control}</header>
      {group.none ? <p className="lb-none"><WithCode text={group.none} /></p>
        : <ol className="lb-rows">{rows.map((row) => <Row key={row.names.join()} row={row} onEach={() => setEach(true)} />)}</ol>}
      {each && fold(group.rows).length < group.rows.length && <button type="button" className="justify-self-start text-sm font-medium underline" onClick={() => setEach(false)}>Show fewer</button>}
    </section>
  );
}

function Relay({ body, down }: { body: RemoteBody; down: boolean }) {
  const host = hostOf(body.relay);
  if (several(body)) {
    return (
      <>
        <h3><Cloud aria-hidden className="size-icon flex-none" /><span>Relays</span></h3>
        <ul className="lb-relays">{relaysOf(body).map((one) => {
          const on = one.away.on || one.service?.connected;
          return <li key={one.id}><b className="font-semibold wrap-anywhere">{one.name}</b> <span>{!on ? "off" : one.service?.connected ? "connected" : "not answering"}</span></li>;
        })}</ul>
        <span>Each passes sealed bytes, reads none, and knows of no other.</span>
      </>
    );
  }
  return (
    <>
      <h3><Cloud aria-hidden className="size-icon flex-none" /><span>Relay</span></h3>
      {host && <span className="font-mono wrap-anywhere">{host}</span>}
      <span>{!host ? "No relay is set for this node yet." : down ? canTurnOn(body) ? "Not answering home." : "Not answering home. The VPS can be checked from a dev machine:" : "Passes sealed bytes. It can read none of them."}</span>
      {down && !canTurnOn(body) && <Command text={`mulebox relay check ${host ?? "m.example.com"} --vps <your-vps>`} />}
    </>
  );
}

export function RouteBoard({ body, node, machines, now, can }: { body: RemoteBody; node: string; machines: Machine[]; now: number; can: boolean }) {
  const queue = useQueue();
  const devices = devicesGroup(body, queue, now), nodes = nodesGroup(body, now);
  const rows = [...devices.rows, ...nodes.rows], link = relayLink(body, now);
  const flow = link.look === "on" ? homeFlow(rows) : undefined, state = LINK[link.look];
  const words = [link.more, flow && bothWays(rows) ? "bytes both ways" : ""].filter(Boolean).join(", ");
  return (
    <div className="lb-net">
      <div className="lb">
        <div className="lb-away">
          <Rows title="Dev machines away" group={devices} control={canTurnOn(body) ? <AwayState body={body} now={now} /> : <AwaySwitch body={body} now={now} can={can} />} />
          <Rows title="Nodes in other places" group={nodes} control={<NodesSwitch body={body} now={now} can={can} />} />
        </div>
        <section className="lb-band" aria-label="Relay"><Relay body={body} down={link.look === "down"} /></section>
        <div className="lb-relay"><Relay body={body} down={link.look === "down"} /></div>
        <div className="lb-link" role="group" aria-label={`The relay to home: ${link.word}${words ? `, ${words}` : ""}`}>
          <Line state={state} flow={flow} /><Line state={state} flow={flow} down />
          <div><State state={state} word={link.word} icon={link.look === "down" ? Unplug : undefined} />{words && <span>{words}</span>}</div>
        </div>
        <section className="lb-home" aria-label="At home">
          <h3><House aria-hidden className="size-icon" />At home <small>your own network</small></h3>
          <div className="lb-item"><span className="lb-name"><Server aria-hidden className="size-icon-s flex-none" />Coordinator</span><span>on {node}. {homeSays(body, rows, now)}</span></div>
          <ul className="lb-nodes">
            {homeNodes(machines, body).map((one) => (
              <li key={one.name} className="lb-item"><span className="lb-name"><Server aria-hidden className="size-icon-s flex-none" />{one.name}</span><span>{one.says}</span></li>
            ))}
          </ul>
          <p className="lb-lan"><Lock aria-hidden className="mt-hair size-icon-s flex-none" /><span>Home nodes and dev machines at home reach the coordinator by SSH on this network. Nothing of theirs passes the relay.</span></p>
        </section>
      </div>
    </div>
  );
}
