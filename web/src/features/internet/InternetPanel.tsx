// What the internet mark opens (docs/design-system/m33/internet.html, option A, "Pressed"): for
// one node each host, what it is for, how it answered and when it was checked; for several, one
// line per node that opens to its hosts, the ones that do not reach it all open. Check now in
// the foot asks every online node to check at once.

import { ChevronRight, CircleCheck, CircleDashed, CircleX, Cloud, CloudAlert, CloudOff, RotateCw, type LucideIcon } from "lucide-react";

import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { ago, clockTime } from "../../lib/format";
import {
  andList, answerText, checkedLine, internetOf, netState, nodeSentence, outHosts, purposeOf, type NetHost, type NetState, type NetSummary,
} from "../../lib/internet";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { openMirrors } from "../../state/internet";
import { tickStore } from "../../state/live";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { FloatPanel } from "../../ui/Float";
import { useNetCheck } from "./useNetCheck";

export const NET_ICON: Record<NetState, LucideIcon> = { connected: Cloud, out: CloudOff, partly: CloudAlert, unknown: CircleDashed };
export const NET_TONE: Record<NetState, string> = { connected: "", out: "text-danger", partly: "text-warning", unknown: "" };

function HostRow({ host, stale, at }: { host: NetHost; stale: boolean; at: number | null }) {
  const Icon = stale || host.ok === null ? CircleDashed : host.ok ? CircleCheck : CircleX;
  const tone = stale || host.ok === null ? "" : host.ok ? "text-passed" : "text-danger";
  return (
    <li className="flex items-center justify-between gap-3 border-line py-2 not-first:border-t first:pt-0">
      <span className="grid min-w-0 flex-1">
        <code className="wrap-anywhere">{host.host}</code>
        {purposeOf(host).what && <span className="text-sm text-ink-2">{purposeOf(host).what}</span>}
      </span>
      <span className={cx("num inline-flex items-center gap-1 text-sm whitespace-nowrap", stale && "text-ink-2")}>
        <Icon aria-hidden className={cx("status-icon size-icon-s", tone)} />{answerText(host, stale, at)}
      </span>
    </li>
  );
}

// The node's hosts, the ones out first.
function Hosts({ machine }: { machine: Machine }) {
  const net = internetOf(machine);
  if (!net?.hosts.length) return null;
  const hosts = [...outHosts(net), ...net.hosts.filter((h) => h.ok !== false)];
  return (
    <ul aria-label={`What ${machine.name} checked`} className="grid">
      {hosts.map((h) => <HostRow key={h.host} host={h} stale={Boolean(net.stale)} at={net.checked_at} />)}
    </ul>
  );
}

// Where the fault can be, or what it means for jobs.
function Say({ machine }: { machine: Machine }) {
  const net = internetOf(machine), now = Date.now() / 1000;
  if (!net) return <p className="text-sm text-ink-2">Its mulebox does not check the internet yet: <code>mulebox setup {machine.name}</code> upgrades it.</p>;
  if (net.stale) {
    return <p className="text-sm text-ink-2">The page has not heard from {machine.name} for {ago(net.checked_at, now).replace(" ago", "")}, so what it reaches now is not known.</p>;
  }
  if (net.state === "out") {
    return (
      <p className="text-sm text-ink-2"><strong className="font-semibold text-ink-1">{machine.name} still answers on your network</strong>, as this
        page is live. The fault is past it: the router, a VPN on the node, or the provider. Jobs that need nothing from outside still run.</p>
    );
  }
  if (net.state === "partly") {
    const hub = outHosts(net).some((h) => h.use === "docker-hub");
    if (!hub) return <p className="text-sm text-ink-2">Jobs that download from what is out of reach may fail.</p>;
    return (
      <div className="grid justify-items-start gap-2">
        <p className="text-sm text-ink-2">Jobs that pull images from Docker Hub may fail. A Docker mirror can serve them meanwhile.</p>
        <Button tone="ghost" aria-haspopup="dialog" onClick={() => openMirrors("internet")}>Docker mirrors</Button>
      </div>
    );
  }
  return null;
}

function NodeLine({ machine }: { machine: Machine }) {
  const state = machine.state === "offline" ? "unknown" : netState(machine), Icon = NET_ICON[state];
  const [open, setOpen] = useState(state === "out" || state === "partly");
  const words = machine.state === "offline" ? `offline, last seen ${machine.last_seen ? clockTime(machine.last_seen) : "a while ago"}`
    : nodeSentence(machine).replace(`${machine.name} `, "").replace(/^Not known: .*/, "not known");
  return (
    <details open={open} onToggle={(event) => setOpen(event.currentTarget.open)} className="border-line py-2 not-first:border-t">
      <summary className="flex cursor-pointer list-none items-center gap-2">
        <strong className="font-semibold">{machine.name}</strong>
        <span className="inline-flex min-w-0 items-center gap-1 text-sm text-ink-2">
          <Icon aria-hidden className={cx("status-icon size-icon-s flex-none", NET_TONE[state])} />{words}
        </span>
        <ChevronRight aria-hidden className={cx("ml-auto size-icon-s flex-none text-ink-2 transition-transform", open && "rotate-90")} />
      </summary>
      {machine.state !== "offline" && <div className="grid gap-3 pt-2"><Hosts machine={machine} /><Say machine={machine} /></div>}
    </details>
  );
}

export function noteOf(summary: NetSummary, machines: Machine[]): string {
  if (machines.length === 1) {
    const m = machines[0];
    return m.state === "offline" ? `${m.name} is offline` : netState(m) === "connected" ? `${m.name} reaches every host it checks` : nodeSentence(m);
  }
  if (!summary.online.length) return "No node is online";
  // Only what is known: a node that has not said, or whose report is old, is said apart.
  const fine = summary.online.filter((m) => netState(m) === "connected").length;
  const unknown = summary.online.filter((m) => netState(m) === "unknown").length;
  const notKnown = unknown ? `; ${unknown} not known` : "";
  if (summary.wrong.length) {
    return `${summary.wrong.length} of ${summary.online.length} online nodes ${summary.wrong.length === 1 ? "does" : "do"} not reach it all${notKnown}`;
  }
  if (!fine) return "Not known";
  if (fine === summary.online.length) return `${fine} online nodes reach every host they check`;
  return `${fine} of ${summary.online.length} online nodes reach${fine === 1 ? "es" : ""} every host ${fine === 1 ? "it checks" : "they check"}${notKnown}`;
}

interface Props { summary: NetSummary; machines: Machine[]; opener: React.RefObject<HTMLElement | null>; onClose: () => void }

export function InternetPanel({ summary, machines, opener, onClose }: Props) {
  useStore(tickStore);
  const token = useStore(tokenStore);
  const check = useNetCheck(summary.online);
  const one = machines.length === 1 ? machines[0] : null;
  const reports = summary.online.map(internetOf).filter((net) => net && !net.stale);
  const latest = Math.max(0, ...reports.map((net) => net?.checked_at ?? 0)) || null;
  // Every online node's report is old: asking would not be heard until it reports again.
  const silent = summary.online.length > 0 && summary.online.every((m) => internetOf(m)?.stale);
  const line = check.problem ?? (check.waiting ? "Asked to check now" : silent ? `Waiting for ${andList(summary.online.map((m) => m.name))}`
    : checkedLine(latest, reports[0]?.every_s ?? null, Date.now() / 1000));
  return (
    <FloatPanel title="Internet" note={noteOf(summary, machines)} opener={opener} onClose={onClose} className="internet-pop"
      foot={(
        <>
          <p role="status" className="num mr-auto text-sm text-ink-2">{line}</p>
          {token && (
            <Button disabled={check.waiting || silent || !summary.online.length} onClick={() => void check.ask()}>
              <RotateCw aria-hidden className="size-icon-s" />{check.waiting ? "Checking" : "Check now"}
            </Button>
          )}
        </>
      )}>
      {one ? (
        <div className="grid gap-3">{one.state === "offline" ? <p className="text-sm text-ink-2">Machines says when it is back.</p>
          : <><Hosts machine={one} /><Say machine={one} /></>}</div>
      ) : (
        <div className="grid">{machines.map((m) => <NodeLine key={m.name} machine={m} />)}</div>
      )}
    </FloatPanel>
  );
}
