// The Machines box of the top row, as tall as its neighbours however many machines there are
// (M33.17, option A of docs/design-system/m33/machines-box.html, the owner's pick): the list
// scrolls inside it. One or two machines get a full row each: state, Pause, the settings button,
// CPU and memory meters, slots, network, and what it offers, in words for one alone. From three
// on each has three short lines with the same readings and buttons. The labels a machine offers
// open in a panel beside the box. Clicking a machine's name shows that machine in CPU, Memory
// and Disk (docs/design-system.md, More than one machine).

import { ChevronRight, Server } from "lucide-react";
import { useRef, useState } from "react";

import { ago, percent, plural, soonest } from "../../lib/format";
import type { Machine, MachinesPanel } from "../../lib/types";
import { pick, type Shown } from "../../state/picked";
import { cx } from "../../ui/cx";
import { Meter } from "../../ui/Meter";
import { Empty, Panel } from "../../ui/Panel";
import { QuestionMark } from "../jobs/JobBits";
import { HealthMark } from "../machines/Health";
import { NodeSettingsButton } from "../machines/NodeSettingsButton";
import { OffersButton, OffersLine, OffersPanel, OffersWords, type Ask } from "../machines/OffersPanel";
import { PauseMark } from "../pauses/PauseMark";
import { HostMark, MachinePause, MachineState, Net, Slots, StepMark, isLive } from "../machines/parts";

const FULL_ROWS = 2;
const FIT = 5;  // short rows that fit with no scrolling; with more, a way to the Machines page

interface RowProps extends Ask { machine: Machine; panel: MachinesPanel; picked: boolean; now: number; alone?: boolean }

// The machine the panels show is told by its whole box, a surface step and a full ring.
const ringed = (picked: boolean) => cx("rounded-m border px-2", picked ? "border-line-strong bg-surface-2" : "border-transparent");
const readingsOf = (machine: Machine) => [["CPU", machine.cpu_pct], ["Mem", machine.mem_pct]]
  .filter((pair): pair is [string, number] => typeof pair[1] === "number");

function Readings({ machine, now, className }: { machine: Machine; now: number; className: string }) {
  const readings = readingsOf(machine);
  if (!readings.length) {
    return (
      <p className="text-sm text-ink-2">
        No live data.{isLive(machine) ? "" : ` Last seen ${ago(machine.last_seen, now)}.`}
      </p>
    );
  }
  return (
    <div className={cx("labels-4 grid", className)}>
      {readings.map(([name, value]) => (
        <Meter key={name} name={name} value={value} text={percent(value)} label={`${machine.name} ${name}: ${percent(value)}`} />
      ))}
    </div>
  );
}

function PickName({ machine, picked, children }: { machine: Machine; picked: boolean; children?: React.ReactNode }) {
  return (
    <button type="button" aria-pressed={picked} onClick={() => pick(machine.name)}
      title={`Show ${machine.name} in CPU, Memory and Disk`}
      className="group inline-flex min-h-ctl-s touch:min-h-ctl-touch min-w-0 items-center gap-2">
      {children}<strong className="truncate font-semibold group-hover:underline">{machine.name}</strong>
    </button>
  );
}

function FullRow({ machine, panel, picked, now, alone, asked, onAsk }: RowProps) {
  const question = soonest(machine.jobs), Offered = alone ? OffersWords : OffersLine;
  return (
    <li><div className={cx("grid gap-2", alone ? "px-2" : `py-3 ${ringed(picked)}`)}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <span className="inline-flex min-w-0 items-center gap-2">
          <PickName machine={machine} picked={picked} /><PauseMark name={machine.name} /><HostMark machine={machine} />
          <StepMark machine={machine} notices={panel.notices} /><HealthMark machine={machine} />
        </span>
        <span className="inline-flex items-center gap-2"><MachineState machine={machine} /><MachinePause machine={machine} /><NodeSettingsButton machine={machine} /></span>
      </div>
      <QuestionMark job={question.job} count={question.count} />
      <Readings machine={machine} now={now} className="gap-1" />
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm text-ink-2">
        <Slots machine={machine} /><Net machine={machine} />
      </div>
      <Offered machine={machine} asked={asked} onAsk={onAsk} />
    </div></li>
  );
}

function ShortRow({ machine, panel, picked, now, asked, onAsk }: RowProps) {
  return (
    <li><div className={cx("grid gap-1 py-1", ringed(picked))}>
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex min-w-0 items-center gap-2">
          <PickName machine={machine} picked={picked}><MachineState machine={machine} iconOnly /></PickName>
          <PauseMark name={machine.name} /><HostMark machine={machine} /><StepMark machine={machine} notices={panel.notices} /><HealthMark machine={machine} />
        </span>
        <span className="inline-flex flex-none items-center gap-1">
          <MachinePause machine={machine} /><NodeSettingsButton machine={machine} /><OffersButton machine={machine} asked={asked} onAsk={onAsk} />
        </span>
      </div>
      <Readings machine={machine} now={now} className="grid-cols-2 gap-3" />
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-sm text-ink-2">
        <Slots machine={machine} words={false} /><Net machine={machine} />
      </div>
    </div></li>
  );
}

export function MachinesBox({ panel, shown, now }: { panel: MachinesPanel | null; shown: Shown; now: number }) {
  const [asked, setAsked] = useState<string | null>(null);   // whose offers are open
  const opener = useRef<HTMLElement | null>(null);
  const rows = panel?.machines ?? [];
  const note = panel ? `${panel.online} of ${panel.total} online, ${plural(panel.free_slots, "slot")} free` : "Waiting for data";
  const icon = <Server aria-hidden className="size-icon" />;
  // The machine CPU, Memory and Disk show, the host too when it is the default: with more than
  // one machine the line says which one the panels are about.
  const isPicked = (m: Machine) => rows.length > 1 && shown.machine?.name === m.name;
  if (!panel || !rows.length) {
    return (
      <Panel title="Machines" label="Machines" icon={icon} note={note}>
        {panel && <Empty title="No machine has checked in yet." hint="A worker shows here once it asks for its first job." />}
      </Panel>
    );
  }
  const Row = rows.length <= FULL_ROWS ? FullRow : ShortRow, open = rows.find((m) => m.name === asked);
  const ask = (name: string) => (button: HTMLButtonElement) => {
    opener.current = button;
    setAsked(asked === name ? null : name);
  };
  return (
    <Panel title="Machines" label="Machines" icon={icon} note={note} className="machines-box pop-host" bodyClassName="flex flex-col px-1">
      <ul className={cx("machines-list", rows.length > 1 && "divide-y divide-line")}>
        {rows.map((m) => (
          <Row key={m.name} machine={m} panel={panel} picked={isPicked(m)} now={now} alone={rows.length === 1}
            asked={asked === m.name} onAsk={ask(m.name)} />
        ))}
      </ul>
      {rows.length > FIT && (
        <a href="#/machines"
          className="mx-2 flex min-h-ctl-s flex-none items-center justify-between border-t border-line-strong text-sm font-medium no-underline hover:underline touch:min-h-ctl-touch">
          <span>All {rows.length} machines</span><ChevronRight aria-hidden className="size-icon-s" />
        </a>
      )}
      {open && <OffersPanel machine={open} opener={opener} onClose={() => setAsked(null)} />}
    </Panel>
  );
}
