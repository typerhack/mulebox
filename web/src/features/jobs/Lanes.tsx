// The Queue tab: the queue by machine (lib/lanes.ts). A lane only for a machine that runs or
// waits for something; the rest are one line of names. A lane with both shows its running
// cards on the left and its line on the right, each under a heading; with only one of the
// two it takes the whole width. Stuck jobs come first: they are the
// one thing here that needs a person. Slots, offers and readings are the Machines box's job.
// The order of the line is one setting for the node: its button is on the Jobs box's tab row
// (JobsBox.tsx), never on a lane. A card whose job just ended holds at its place for a moment
// before it leaves (EndedCard.tsx, M33.15), and keeps its lane for as long.

import type { ReactNode } from "react";

import { placeHeld } from "../../lib/ended";
import { useStore } from "../../lib/store";
import { heldStore, type HeldCard } from "../../state/ended";

import { ago, plural } from "../../lib/format";
import { holdWhat, isHold } from "../../lib/hold";
import { groupLanes, usualNote, type Lane } from "../../lib/lanes";
import type { Job, MachinesPanel, QueueSnapshot } from "../../lib/types";
import { Empty } from "../../ui/Panel";
import { Status } from "../../ui/Status";
import { MachineState } from "../machines/parts";
import { EndedCard } from "./EndedCard";
import { HoldCard } from "./HoldBits";
import { JobCard } from "./JobCard";
import { Shelf } from "./Shelf";
import { WaitList } from "./WaitList";

interface LaneBoxProps {
  title: string;
  state?: ReactNode;
  note: ReactNode;
  sub?: string | null;
  children?: ReactNode;
}

const LaneBox = ({ title, state, note, sub, children }: LaneBoxProps) => (
  <section aria-label={title} className="grid min-w-0 gap-2 border-t border-line pt-4 first:border-t-0 first:pt-0">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <strong className="text-lg font-semibold">{title}</strong>{state}
      <span className="num ml-auto min-w-0 text-right text-sm whitespace-normal text-ink-2 max-md:order-last max-md:ml-0 max-md:basis-full max-md:text-left">{note}</span>
    </div>
    {sub && <p className="text-sm text-ink-2">{sub}</p>}
    {children}
  </section>
);

const COLUMN = "text-sm font-semibold text-ink-2";

function laneNote(lane: Lane): string {
  const holds = lane.running.filter(isHold), running = lane.running.length - holds.length;
  return [holds.length && `${holds.map(holdWhat).join(", ")} held`, running && `${running} running`,
          lane.beside.length && `${lane.beside.length} beside the slots`,
          lane.waiting.length && `${lane.waiting.length} waiting for it`, usualNote(lane.waiting)].filter(Boolean).join(", ");
}

const lineNote = (jobs: Job[]) => [`${jobs.length} waiting`, usualNote(jobs)].filter(Boolean).join(", ");

function MachineLane({ lane, held, total, now }: { lane: Lane; held: HeldCard[]; total: number; now: number }) {
  const m = lane.machine;
  const offline = m?.state === "offline";
  const running = lane.running.map((job) => (isHold(job) ? <HoldCard key={job.job_id} job={job} total={total} />
    : <JobCard key={job.job_id} job={job} cores={m?.cores} total={total} />));
  const cards = placeHeld(running, held, (one) => <EndedCard key={one.id} held={one} cores={m?.cores} total={total} />);
  const left = cards.length > 0 || lane.beside.length > 0;
  const both = left && lane.waiting.length > 0;
  const onlyHeld = cards.length > 0 && lane.running.every(isHold) && !held.length && !lane.beside.length;
  const line = <WaitList jobs={lane.waiting} total={total} machineCount={null} label={`Waiting for ${lane.name}`} />;
  return (
    <LaneBox title={lane.name} note={laneNote(lane)}
      state={m ? <MachineState machine={m} /> : <Status state="unknown" word="Not listed yet" />}
      sub={offline ? `Offline, last seen ${ago(m.last_seen, now)}. What waits for it starts when it is back.` : null}>
      {/* One tree for both layouts, so a change in the line never draws the cards anew (a held
          card's reveal and hold go on, EndedCard.tsx): split, the cards on the left and the line
          on the right; whole, both straight in the lane (`contents`). */}
      <div className={both ? "lane-split" : "contents"}>
        <div className={both ? "grid gap-2 content-start" : "contents"}>
          {both && <h3 className={COLUMN}>{onlyHeld ? "Held" : "Running"}</h3>}
          {cards.length > 0 && <div className={both ? "run-cards" : "auto-cards"}>{cards}</div>}
          <Shelf jobs={lane.beside} cores={m?.cores} total={total} />
        </div>
        {both ? <div className="lane-wait"><h3 className={COLUMN}>Waiting in line</h3>{line}</div> : line}
      </div>
    </LaneBox>
  );
}

interface Props { snapshot: QueueSnapshot; machines: MachinesPanel | null }

export function Lanes({ snapshot, machines }: Props) {
  const held = useStore(heldStore);
  const { lanes, quiet, shared, stuck, total } = groupLanes(snapshot, machines, held.map((one) => one.worker));
  const now = Date.now() / 1000;
  const count = (machines?.machines ?? []).length;
  if (!lanes.length && !quiet.length && !shared.length && !stuck.length) {
    return <Empty title="No machine has checked in yet." hint="Jobs show here once a worker is online." />;
  }
  const nothing = !lanes.length && !shared.length && !stuck.length;
  return (
    <div className="@container grid gap-5">
      {stuck.length > 0 && (
        <LaneBox title="No machine fits" note={lineNote(stuck)}
          state={<Status state="stuck" word="Stuck" />} sub="Nothing offers what these need.">
          <WaitList jobs={stuck} total={total} machineCount={null} label="Waiting, no machine fits" />
        </LaneBox>
      )}
      {lanes.map((lane) => <MachineLane key={lane.name} lane={lane} total={total} now={now}
        held={held.filter((one) => one.worker === lane.name)} />)}
      {shared.length > 0 && (
        <LaneBox title="Next free machine" note={lineNote(shared)}
          sub="More than one machine can run these. They start in this order.">
          <WaitList jobs={shared} total={total} machineCount={count} label="Waiting for the next free machine" />
        </LaneBox>
      )}
      {nothing && <Empty title="Nothing is running or waiting." hint="Send a job with `mulebox check` from a project." />}
      {quiet.length > 0 && !nothing && (
        <LaneBox title={`Nothing running on ${quiet.length === 1 ? quiet[0].name : plural(quiet.length, "machine")}`}
          note={quiet.length > 1 ? <a href="#/machines">All machines</a> : ""} state={quiet.length === 1 && quiet[0].machine ? <MachineState machine={quiet[0].machine} /> : undefined}>
          {quiet.length > 1 && (
            <p className="flex flex-wrap gap-x-4 gap-y-2 text-ink-2">
              {quiet.map((lane) => (
                <span key={lane.name} className="inline-flex items-center gap-2 whitespace-nowrap">
                  {lane.machine && <MachineState machine={lane.machine} iconOnly />}{lane.name}
                </span>
              ))}
            </p>
          )}
        </LaneBox>
      )}
    </div>
  );
}
