// A node's settings in the Settings window's Nodes category, in the panels of the top row: a panel per setting with
// what mulebox suggests and why, what the viewer set, and what the node runs with now, where an
// edit reads "unsaved" until Save and a saved change "pending" until the node took it. Beside
// them, what the node itself reports, locked.

import { Clock, Download, FlaskConical, Zap, Lock, PenLine, RotateCcw, SquareStack } from "lucide-react";
import { useId, type ReactNode } from "react";

import { ago, plural } from "../../lib/format";
import { DEV_MODES, SLOTS_RANGE, devLabel, rowOf,
         type Draft, type Mark, type NodeSettings, type SettingKey } from "../../lib/nodeSettings";
import type { Machine } from "../../lib/types";
import { IconButton } from "../../ui/Button";
import { Fact, Panel } from "../../ui/Panel";
import { Segmented } from "../../ui/Segmented";
import { Stepper } from "../../ui/Stepper";
import { OwnerRoom } from "./OwnerRoom";
import { Slices } from "./SlicesPanel";
import { ChecksLink } from "./ChecksLink";
import { Offers } from "./parts";

interface Props {
  machine: Machine;
  view: NodeSettings;
  draft: Draft;
  locked: boolean;                          // nothing here can be changed
  busy: boolean;                            // a save is on its way: no edit until it is back
  onEdit: (change: Draft) => void;
  onDrop: (key: SettingKey) => void;        // take a pending change back
  children?: ReactNode;                     // more panels, before what the node reports (the least free space)
}

// One fact of a setting, as the top panels write theirs: its name on the left, its value on the
// right, and under both a line that says why or what happens next.
export function Row({ label, note, noteId, children }: { label: string; note?: ReactNode; noteId?: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap content-start items-center justify-between gap-x-3 gap-y-1 py-3 text-sm last:pb-0">
      <span className="text-ink-2">{label}</span>
      <div data-label={label} className="contents">
        {children}
        {note && <small id={noteId} className="basis-full text-sm text-ink-2">{note}</small>}
      </div>
    </div>
  );
}

interface RunsProps { now: ReactNode | null; yours: ReactNode; mark: Mark; online: boolean; same: boolean; drop?: () => void; busy: boolean }

export function RunsWith({ now, yours, mark, online, same, drop, busy }: RunsProps) {
  const Icon = mark === "unsaved" ? PenLine : Clock;
  return (
    <Row label="Runs with"
      note={mark === "unsaved" ? "sent to the node when you save"
        : mark === "pending" ? (online ? "the node takes it on its next check-in" : "the node takes it when it is back online")
        : same ? "as suggested" : ""}>
      <span className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-x-3 gap-y-1">
        <span className="num font-medium">{now === null ? "Not reported" : <>{now} now</>}</span>
        {mark && (
          <span className="num inline-flex items-center gap-1 font-medium">
            <Icon aria-hidden className="status-icon size-icon-s text-queued" />{yours} {mark}
          </span>
        )}
        {mark === "pending" && drop && (
          <button type="button" disabled={busy} onClick={drop}
            className="inline-flex min-h-ctl-s items-center justify-center font-medium underline touch:min-h-ctl-touch touch:min-w-ctl-touch off:text-ink-3">
            Drop it
          </button>
        )}
      </span>
    </Row>
  );
}

export const ROWS = "divide-y divide-line";
export const meaning = (text: string) => <p className="pb-3 text-sm text-ink-2">{text}</p>;

export function SettingsRows({ machine, view, draft, locked, busy, onEdit, onDrop, children }: Props) {
  const devSays = useId();
  const range = view.choices?.slots ?? SLOTS_RANGE;
  const slots = rowOf(view, draft, "slots");
  const dev = rowOf(view, draft, "dev");
  const devKnown = typeof view.current?.dev === "boolean";  // a node older than 1.23 has none
  const mine = slots.yours ?? machine.slots;
  const suggested = view.suggested?.slots;
  const drop = (key: SettingKey) => (locked ? undefined : () => onDrop(key));
  return (
    <div className="@container">
      <div className="setting-panels">
        <Panel subgrid title="Slots" label="Slots" icon={<SquareStack aria-hidden className="size-icon" />} bodyClassName={ROWS}>
          {meaning(`Jobs at once, ${range.min} to ${range.max}`)}
          <Row label="Suggested" note={suggested ? `from ${view.suggested?.reason}` : "the node has not reported its cores and memory"}>
            {suggested ? <span className="num font-medium">{suggested}</span> : <span>None yet</span>}
          </Row>
          <Row label="Yours">
            <span className="inline-flex items-start gap-2">
              {!locked && !busy && suggested !== undefined && suggested !== mine && (
                <IconButton label={`Use the suggested ${suggested}`} className="size-ctl"
                  tip={`Sets ${suggested} as your value: a fixed number, kept until you change it`}
                  onClick={() => onEdit({ slots: suggested })}>
                  <RotateCcw aria-hidden className="size-icon" />
                </IconButton>
              )}
              <Stepper value={mine} min={range.min} max={range.max} label="Slots" unit="slot" disabled={locked || busy}
                onChange={(next) => onEdit({ slots: next, ...(boostsOver(view, draft, next) ? { boosts: next } : {}) })} />
            </span>
          </Row>
          <RunsWith now={slots.now ?? machine.slots} yours={slots.yours} mark={slots.mark} online={view.online}
            same={slots.now !== null && slots.now === suggested} drop={drop("slots")} busy={busy} />
        </Panel>
        <Panel subgrid title="Dev mode" label="Dev mode" icon={<FlaskConical aria-hidden className="size-icon" />} bodyClassName={ROWS}>
          {meaning("For a node you are setting up or trying out")}
          <Row label="Suggested" note="the default for every node">
            <span className="font-medium">Off</span>
          </Row>
          <Row label="Yours" noteId={devSays}
            note={devKnown ? DEV_MODES.find((choice) => choice.value === (dev.yours ? "on" : "off"))?.says
                           : "The node runs a mulebox older than 1.23, which has no dev mode."}>
            <Segmented label="Dev mode" describedBy={devSays} disabled={locked || busy || !devKnown}
              value={dev.yours ? "on" : "off"} choices={DEV_MODES}
              onChange={(next) => onEdit({ dev: next === "on" })} />
          </Row>
          <RunsWith now={devKnown ? devLabel(dev.now) : null} yours={devLabel(dev.yours)}
            mark={dev.mark} online={view.online} same={dev.now === false}
            drop={drop("dev")} busy={busy} />
        </Panel>
        {typeof view.current?.boosts === "number" && (  /* a node older than 1.117 has none */
          <Boosts view={view} draft={draft} slots={mine} off={locked || busy} busy={busy}
            onEdit={onEdit} drop={drop("boosts")} />
        )}
        {typeof view.current?.downloads === "number" && (  /* a node older than 1.199 has none */
          <Downloads view={view} draft={draft} off={locked || busy} busy={busy} onEdit={onEdit} drop={drop("downloads")} />
        )}
        {typeof view.current?.slices === "boolean" && (  /* a node older than 1.141 has none */
          <Slices view={view} draft={draft} off={locked || busy} busy={busy} onEdit={onEdit} drop={drop} />
        )}
        {typeof view.current?.keep_cores === "number" && (  /* a node older than 1.38 has none */
          <OwnerRoom view={view} draft={draft} cores={typeof machine.cores === "number" ? machine.cores : null}
            off={locked || busy} busy={busy} onEdit={onEdit} drop={drop} />
        )}
        {children}
        <Panel subgrid title="Reported by the node" label="Reported by the node" icon={<Lock aria-hidden className="size-icon" />}>
          {meaning("Set in its node.toml")}
          <div className="row-span-3 flex flex-col gap-2 border-t border-line pt-3">
            <Fact name="Version">{view.version ?? machine.version ?? "not reported"}</Fact>
            <Fact name="State">
              {view.online ? `Online, ${plural(view.running ?? machine.jobs.length, "job")} running${view.draining ? ", paused" : ""}`
                           : `Offline, last seen ${ago(machine.last_seen, Date.now() / 1000)}`}
            </Fact>
            {typeof machine.cores === "number" && <Fact name="System">{plural(machine.cores, "core")}</Fact>}
            {machine.capabilities.length ? <Offers machine={machine} word /> : <Fact name="Offers">nothing named</Fact>}
            <Fact name="Its checks"><ChecksLink machine={machine} /></Fact>
          </div>
        </Panel>
      </div>
    </div>
  );
}

// Fewer slots than boosts: the boosts come down with them, as the node refuses more.
function boostsOver(view: NodeSettings, draft: Draft, slots: number) {
  const boosts = rowOf(view, draft, "boosts").yours;
  return typeof boosts === "number" && boosts > slots;
}

// How many boosted jobs run at once (docs/design.md, How many boosts at once): past it, a new
// boost takes over the oldest; under it, a waiting boosted job starts beside the others.
function Boosts({ view, draft, slots, off, busy, onEdit, drop }: {
  view: NodeSettings; draft: Draft; slots: number; off: boolean; busy: boolean;
  onEdit: (change: Draft) => void; drop?: () => void;
}) {
  const boosts = rowOf(view, draft, "boosts");
  const max = Math.max(1, Math.min(view.choices?.boosts?.max ?? slots, slots));
  const mine = boosts.yours ?? 1;
  return (
    <Panel subgrid title="Boosts at once" label="Boosts at once" icon={<Zap aria-hidden className="size-icon" />} bodyClassName={ROWS}>
      {meaning(`Boosted jobs that run side by side, 1 to ${max}`)}
      <Row label="Suggested" note="a new boost takes over the one before">
        <span className="num font-medium">1</span>
      </Row>
      <Row label="Yours" note={mine > 1 ? `a boost past ${mine} takes over the oldest; boosted jobs share the node equally`
                                        : "a new boost takes over the running one"}>
        <Stepper value={mine} min={1} max={Math.max(max, mine)} label="Boosts at once" unit="boost" disabled={off}
          onChange={(next) => onEdit({ boosts: next })} />
      </Row>
      <RunsWith now={boosts.now} yours={boosts.yours} mark={boosts.mark} online={view.online}
        same={boosts.now === 1} drop={drop} busy={busy} />
    </Panel>
  );
}

// How many waiting jobs download at once (docs/design.md, Downloads while a job waits in line).
// One that is done and waits for a slot does not count, so the next starts at once.
function Downloads({ view, draft, off, busy, onEdit, drop }: {
  view: NodeSettings; draft: Draft; off: boolean; busy: boolean; onEdit: (change: Draft) => void; drop?: () => void;
}) {
  const downloads = rowOf(view, draft, "downloads");
  return (
    <Panel subgrid title="Downloads at once" label="Downloads at once" icon={<Download aria-hidden className="size-icon" />} bodyClassName={ROWS}>
      {meaning("Waiting jobs that download before they get a slot")}
      <Row label="Suggested" note="more share the same connection">
        <span className="num font-medium">2</span>
      </Row>
      <Row label="Yours" note="a job that is done waits for its slot, and the next one downloads">
        <Stepper value={downloads.yours ?? 2} min={1} max={view.choices?.downloads?.max ?? 64} label="Downloads at once" unit="download" disabled={off}
          onChange={(next) => onEdit({ downloads: next })} />
      </Row>
      <RunsWith now={downloads.now} yours={downloads.yours} mark={downloads.mark} online={view.online}
        same={downloads.now === 2} drop={drop} busy={busy} />
    </Panel>
  );
}
