// The pieces every view of a machine shares: its state, the host mark, the out-of-step mark,
// its slots and places as icon boxes, its network, what it offers and its Pause button.

import { ArrowDown, ArrowUp, Cpu, Feather, House, LoaderCircle, OctagonAlert, Pause, Play, Rabbit, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { controlMachine, problemText, tokenStore } from "../../lib/api";
import { plural, rate } from "../../lib/format";
import { heldText } from "../../lib/hold";
import { useStore } from "../../lib/store";
import type { Machine, Notice } from "../../lib/types";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { Status } from "../../ui/Status";
import { Tip } from "../../ui/Tip";

export const isLive = (m: Machine) => m.state !== "offline";
export const isHeld = (m: Machine) => m.state === "draining";

// The server says `draining` for a paused machine; to a person it is paused, whatever still finishes.
export function shownState(m: Machine): { state: string; word: string; tip?: string } {
  if (m.state === "offline") return { state: "offline", word: "Offline" };
  if (m.state === "draining") {
    const left = m.jobs.length;
    return { state: "paused", word: "Paused", tip: `Paused: takes no new jobs${left ? `; ${plural(left, "running job")} ${left === 1 ? "finishes" : "finish"} first` : ""}` };
  }
  if (m.state === "dev") return { state: "dev", word: "Dev", tip: "Dev mode: takes only jobs sent to it with --on" };
  if (m.state === "resting") return { state: "resting", word: "Resting", tip: "Resting: takes no job until its check passes" };
  const held = heldText(m);
  if (held && (m.held_slots ?? 0) >= m.slots) return { state: "held", word: "Held", tip: `${held}: nothing starts here meanwhile` };
  if (m.state === "busy") return { state: "busy", word: "Busy", tip: "Busy: every slot is in use" };
  return { state: "idle", word: m.jobs.length ? "Working" : "Idle", tip: "Takes jobs" };
}

export function MachineState({ machine, iconOnly }: { machine: Machine; iconOnly?: boolean }) {
  const { state, word, tip } = shownState(machine);
  return <Status state={state} word={word} tip={tip} iconOnly={iconOnly} still={state !== "busy"} />;
}

export const HostMark = ({ machine }: { machine: Machine | null }) => (machine?.host ? (
  <Tip text="Dashboard host">
    <span role="img" aria-label="Dashboard host" className="inline-grid place-items-center text-ink-2">
      <House aria-hidden className="size-icon-s" />
    </span>
  </Tip>
) : null);

// A worker on another mulebox than the coordinator, as the notices say (dashboard/notices.py).
export function StepMark({ machine, notices }: { machine: Machine; notices: Notice[] | undefined }) {
  const notice = notices?.find((n) => n.kind === "worker" && n.name === machine.name);
  if (!notice) return null;
  const text = `Out of step: ${notice.text} ${notice.fix}`.replaceAll("`", "");
  return (
    <Tip text={text}>
      <span role="img" aria-label="Out of step" className="inline-grid place-items-center">
        <OctagonAlert aria-hidden className="status-icon size-icon-s text-danger" />
      </span>
    </Tip>
  );
}

export function usedSlots(m: Machine): number {
  if (!isLive(m)) return 0;
  // A hold is one row that may take several slots, or all of them.
  const taken = m.jobs.filter((job) => job.kind !== "hold").length + (m.held_slots ?? 0);
  return isHeld(m) || m.state === "dev" || m.state === "resting" ? Math.min(m.slots, taken) : Math.max(0, m.slots - m.free_slots);
}

export function slotsText(m: Machine): string {
  if (!isLive(m)) return `${m.slots} ${m.slots === 1 ? "slot" : "slots"}`;
  if (isHeld(m)) return `takes no new jobs, ${m.jobs.length} running`;
  if (m.state === "dev") return `takes only jobs sent with --on, ${m.jobs.length} running`;
  if (m.state === "resting") return m.jobs.length ? `takes no job, ${m.jobs.length} running` : "takes no job";
  return `${m.free_slots} of ${m.slots} ${m.slots === 1 ? "slot" : "slots"} free${m.held_slots ? `, ${m.held_slots} held` : ""}`;
}

// The quick place, while the order of the line has one (docs/design.md, Order modes and the
// quick lane), and the light place, while the owner has it on (The light place): said in the row
// only while a job runs in one, always in the boxes' name.
const PLACES: [("quick_place" | "light_place"), string, LucideIcon][] = [["quick_place", "quick place", Rabbit], ["light_place", "light place", Feather]];

function Box({ Icon, state }: { Icon: LucideIcon; state: "free" | "busy" | "held" }) {
  return <i data-place={state} className={cx("place-box", state, state === "held" && "slot-held")}><Icon aria-hidden /></i>;
}

// Each slot a chip and each place its own icon (docs/design-system/m16/light-place.html, part 3,
// the owner's pick): outlined when free, filled when busy.
export function Slots({ machine, words = true }: { machine: Machine; words?: boolean }) {
  // Held slots come first and are hatched in ink: told from a busy one (solid) and a free one
  // (empty) by shape, never by colour (design-system/holds/, option B's slot boxes).
  const used = usedSlots(machine), by = heldText(machine);
  const places = isLive(machine) ? PLACES.filter(([key]) => machine[key]) : [];
  const say = ([key, name]: (typeof PLACES)[number]) => `${name} ${machine[key]}`;
  const busy = places.filter(([key]) => machine[key] === "busy"), free = places.filter(([key]) => machine[key] !== "busy");
  const text = [slotsText(machine), ...(busy.length > 1 ? ["both places busy"] : busy.map(say))].join(", ");
  const name = [slotsText(machine), ...places.map(say)].join(", ");
  const held = isLive(machine) ? Math.min(machine.held_slots ?? 0, used) : 0;
  const tip = words ? free.map((place) => `The ${say(place)}`).join(". ") : name;
  return (
    <span className="inline-flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1" title={[tip, by].filter(Boolean).join(". ") || undefined}>
      <span role="img" aria-label={by ? `${name}. ${by}` : name} className="inline-flex max-w-full flex-wrap gap-1">
        {Array.from({ length: machine.slots }, (_, index) => (
          <Box key={index} Icon={Cpu} state={index < held ? "held" : index < used ? "busy" : "free"} />
        ))}
        {places.map(([key, , Icon]) => <Box key={key} Icon={Icon} state={machine[key] === "busy" ? "busy" : "free"} />)}
      </span>
      {words && <span className="num">{text}</span>}
    </span>
  );
}

// Text only: a rate has no fixed top, so a bar would mean nothing. Counts the machine's
// physical interfaces, so a VPN tunnel's traffic is not added to Wi-Fi's.
export function Net({ machine }: { machine: Machine }) {
  const { net_in_kib_s: inbound, net_out_kib_s: outbound } = machine;
  if (typeof inbound !== "number" || typeof outbound !== "number") return null;
  return (
    <span aria-label="Network" className="num inline-flex flex-wrap items-center gap-x-2 gap-y-1">
      <span title="Coming in" className="inline-flex items-center gap-1"><ArrowDown aria-hidden className="size-icon-s" />{rate(inbound)}</span>
      <span title="Going out" className="inline-flex items-center gap-1"><ArrowUp aria-hidden className="size-icon-s" />{rate(outbound)}</span>
    </span>
  );
}

export const Offers = ({ machine, word }: { machine: Machine; word?: boolean }) => (machine.capabilities.length ? (
  <p className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-sm text-ink-2">
    {word && "Offers"}
    {machine.capabilities.map((name) => {
      // held back while one of its checks fails (docs/design.md, A node that rests)
      const off = machine.state !== "offline" && machine.health?.withheld.includes(name);
      return (
        <code key={name} title={off ? `Held back until its check passes` : undefined}
          aria-label={off ? `${name}, held back` : undefined}
          className={cx("rounded-s border border-line bg-surface-2 px-1 text-xs whitespace-nowrap", off && "text-ink-3 line-through")}>{name}</code>
      );
    })}
  </p>
) : null);

// Pause: no new jobs there, what runs finishes (`mulebox machine pause|resume`). Until the
// machines event shows the change the button waits; a refusal is said beside it.
export function MachinePause({ machine }: { machine: Machine }) {
  const token = useStore(tokenStore);
  const [asked, setAsked] = useState<{ held: boolean } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  if (!token || !isLive(machine)) return null;
  const held = isHeld(machine);
  const waiting = asked !== null && asked.held === held;  // not shown by the server yet
  const act = async () => {
    setProblem(null);
    setAsked({ held });
    try {
      await controlMachine(machine.name, held ? "resume" : "pause");
    } catch (failure) {
      setAsked(null);
      setProblem(`Not changed. ${problemText(failure)}`);
    }
  };
  return (
    <span className="inline-flex items-center gap-2">
      {problem && <span role="alert" className="text-sm font-medium whitespace-normal">{problem}</span>}
      <IconButton small disabled={waiting} onClick={() => void act()}
        label={`${held ? "Resume" : "Pause"} ${machine.name}`}
        tip={waiting ? (held ? "Resuming" : "Pausing")
          : held ? "Let this machine take jobs again" : "Take no new jobs here; what runs finishes"}>
        {waiting ? <LoaderCircle aria-hidden className="size-icon-s animate-spin" /> : held ? <Play aria-hidden className="size-icon-s" /> : <Pause aria-hidden className="size-icon-s" />}
      </IconButton>
    </span>
  );
}
