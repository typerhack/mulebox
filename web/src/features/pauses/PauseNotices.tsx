// Every pause in force, a notice each (the user's pick, option A of docs/design-system/pauses/,
// now in the notices panel): what is paused and the reason in the asker's own words, then who
// asked, from which dev machine and folder, since and until when, what it does to the work, and
// Resume. Listed from the moment a pause starts, also when no job waits behind it, so a pause is
// never silent. Calm, in ink: a pause is someone's choice, not a fault; a hold has its hand.
// Whole-node stops come first, as the snapshot lists them, and stop work: they are the line kept
// in sight, as is every other pause once no node is left that takes a job.

import { Bot, Hand, Pause as PauseIcon } from "lucide-react";

import { keyOf, pauseEffect, pauseTitle, whyQuoted, whyShown, type Pause } from "../../lib/pauses";
import type { Machine, QueueSnapshot } from "../../lib/types";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { PauseLift } from "./PauseLift";
import { PauseWho, PauseWhy } from "./PauseWho";

function PauseBody({ pause, snapshot, machines }: { pause: Pause; snapshot: QueueSnapshot; machines: Machine[] }) {
  const title = pauseTitle(pause, snapshot, machines);
  const why = (whyShown(pause) || pause.kind !== "node") && <PauseWhy pause={pause} quoted={whyQuoted(pause)} />;
  return (
    <NoticeBody head={`${title}.`} rest={why}
      who={<><PauseWho pause={pause} /><p className="text-sm text-ink-2">{pauseEffect(pause, snapshot)}</p></>}>
      <PauseLift pause={pause} title={title} />
    </NoticeBody>
  );
}

// A node that takes nothing because of this pause: drained, or held whole.
const stopsNode = (pause: Pause) => pause.kind === "machine"
  || (pause.kind === "hold" && pause.state === "running" && (pause.holds ?? "the whole node") === "the whole node");

export function pauseNotices(pauses: Pause[], snapshot: QueueSnapshot | null, machines: Machine[]): Notice[] {
  if (!snapshot) return [];
  const stopped = new Set(pauses.filter(stopsNode).map((pause) => pause.target));
  // A node that rests takes no job either way: it is not one that could still take the work.
  const able = machines.filter((machine) => machine.state !== "offline" && !machine.health?.resting && machine.state !== "resting");
  const none = able.length > 0 && able.every((machine) => stopped.has(machine.name));
  return pauses.map((pause): Notice => {
    const stops = pause.kind === "node" || (none && stopsNode(pause) && able.some((machine) => machine.name === pause.target));
    return {
      // With its start: a new pause of the same thing is a new notice, not one hidden earlier.
      id: `pause:${keyOf(pause)}@${pause.at ?? ""}`, group: stops ? "stops" : "know", level: "calm", hideable: !stops,
      Icon: pause.kind === "hold" ? (pause.by?.agent ? Bot : Hand) : PauseIcon,
      content: <PauseBody pause={pause} snapshot={snapshot} machines={machines} />,
    };
  });
}
