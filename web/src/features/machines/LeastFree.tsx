// The least free space before a node rests (docs/design.md, A node that rests; 1.41): the one
// setting of its health, in the Settings window's Nodes category. Its checks stay on Machines.

import { HardDrive } from "lucide-react";
import { useId } from "react";

import { bytes } from "../../lib/format";
import { MIN_FREE_DEFAULT, memoryGb, rowOf, type Draft, type NodeSettings, type SettingKey } from "../../lib/nodeSettings";
import type { Machine } from "../../lib/types";
import { Panel } from "../../ui/Panel";
import { Stepper } from "../../ui/Stepper";
import { ROWS, Row, RunsWith, meaning } from "./SettingsRows";

interface Props {
  machine: Machine;
  view: NodeSettings;
  draft: Draft;
  locked: boolean;
  busy: boolean;
  onEdit: (change: Draft) => void;
  onDrop: (key: SettingKey) => void;
}

const LOW_SHARE_LINE = 10_000_000_000;
const spaced = (size: string | null | undefined) => String(size ?? "-").replace(/(\d)([A-Z])/, "$1 $2");  // "5GB": "5 GB"

export function LeastFree({ machine, view, draft, locked, busy, onEdit, onDrop }: Props) {
  const says = useId();
  const floor = rowOf(view, draft, "min_free"), reported = view.current?.min_free !== undefined;
  const gb = memoryGb(floor.yours ?? MIN_FREE_DEFAULT) ?? 5;
  const max = view.choices?.min_free?.max_gb ?? 1000, total = machine.disk_total;
  const warnAt = total ? Math.max(LOW_SHARE_LINE, total * 0.1) : LOW_SHARE_LINE;
  if (!reported) return null;
  return (
    <Panel subgrid title="Least free space" label="Least free space" icon={<HardDrive aria-hidden className="size-icon" />} bodyClassName={ROWS}>
      {meaning(`Under this, ${machine.name} rests: a job needs room to check out and install.`)}
      <Row label="Suggested" note="the default for every node"><span className="num font-medium">5 GB</span></Row>
      <Row label="Yours" noteId={says}
        note={`You are warned long before, under ${bytes(warnAt)} free${total ? ` of ${bytes(total)}` : ""}, and its cleanup runs then.`}>
        <Stepper value={gb} min={view.choices?.min_free?.min_gb ?? 1} max={max} label="Least free space" unit="GB" units="GB"
          disabled={locked || busy} onChange={(next) => onEdit({ min_free: `${next}GB` })} />
      </Row>
      <RunsWith now={floor.now === null ? null : spaced(floor.now)} yours={spaced(floor.yours)} mark={floor.mark}
        online={view.online} same={floor.now === MIN_FREE_DEFAULT} drop={() => onDrop("min_free")} busy={busy} />
    </Panel>
  );
}
