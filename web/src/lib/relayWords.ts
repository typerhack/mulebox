// The words of the relay's switch on a dev machine's own page (M36.2; design.md, The relay, switched from
// the dev machine). Only what is known is said: a VPS that is silent leaves two reasons, and both are named.

import { duration, jobName } from "./format";
import { when } from "./remote";
import type { QueueSnapshot } from "./types";
import type { OwnRelay, RelayBody } from "../state/relaySwitch";

export const NODE_WAIT_S = 90;   // a node comes back within about a minute of the relay's start

export interface Says { look: "on" | "off" | "unknown"; word: string; more: string }
export function relaySays({ relay, vps }: Pick<RelayBody, "relay" | "vps">, now: number): Says {
  if (relay.state === "off") return { look: "off", word: "Off", more: "" };
  if (relay.state === "unknown") return { look: "unknown", word: "Not known", more: vps ? "Its VPS does not answer this machine's ssh." : "This machine was not told which VPS it runs on." };
  if (relay.nodes) return { look: "on", word: "On", more: "Nodes in other places keep it on, so no time stops it." };
  if (relay.until && relay.until > now) return { look: "on", word: `On until ${when(relay.until, now)}`, more: `${duration(relay.until - now)} left.` };
  return { look: "on", word: "On", more: "Until it is stopped." };
}

// Why the node does not answer, in one or two sentences; null while it does.
export function silentSays({ relay, home, node, relays }: RelayBody, live: boolean): { head: string; rest: string } | null {
  if (live || home) return null;
  const uses = relays?.filter((one) => one.use).length ?? 1;
  if (uses > 1) {
    if (relay.state === "off") return { head: `Both relays this machine uses are off. ${node} cannot be reached from here.`, rest: "Jobs there go on." };
    if (relay.state === "on") return { head: `A relay of this machine runs, but ${node} does not answer through it.`, rest: "Its own lock may be shut there, which only home opens, or it is off or has no internet." };
    return { head: `${node} cannot be reached through either relay of this machine.`, rest: `Either they are off, or ${node} is not connected to them: its lock is shut, or it is off or has no internet.` };
  }
  if (relay.state === "off") return { head: `The relay is off. ${node} cannot be reached from here.`, rest: "Jobs there go on." };
  if (relay.state === "on") return { head: `The relay runs, but ${node} has not connected.`, rest: "Its own lock may be shut, which only home opens, or it is off or has no internet." };
  return { head: `${node} cannot be reached through the relay.`, rest: `Either the relay is off, or ${node} is not connected to it: its lock is shut, or it is off or has no internet.` };
}

// Who is cut off when one of several relays stops.
export function cutsOff({ home, node, relays = [] }: RelayBody, relay: OwnRelay): string {
  const others = "Every machine away that has no backup, and nodes in other places that use it, are cut off.";
  if (home) return `At home nothing changes for this machine. ${others}`;
  if (!relay.use) return `This machine does not come by it. ${others}`;
  const next = relays.find((one) => one.use && one.id !== relay.id && one.relay.state === "on");
  return `${next ? `This machine goes on by ${next.name}, if ${node} is connected there.` : `This machine has no other relay that runs, so it loses ${node} if it came by this one.`} ${others}`;
}

// What this machine loses when the relay stops: its transfers, by the job's name.
export function losing(queue: QueueSnapshot | null, device: string | null): string[] {
  return [...queue?.running ?? [], ...queue?.queued ?? [], ...queue?.recent ?? []]
    .filter((job) => job.transfer && job.transfer.device === device && job.transfer.state === "moving")
    .map((job) => `${job.transfer!.kind === "download" ? "the download of" : "the upload of"} ${jobName(job)}`);
}
