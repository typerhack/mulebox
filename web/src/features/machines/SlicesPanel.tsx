// Job slices (docs/design.md, A boost that reaches every part of a job; M16.14): whether each job
// runs in a slice of its own, so a boost reaches all of it, and how much all jobs together weigh
// against the owner's own session. Only a node with the mulebox-slices service installed uses it.

import { Layers } from "lucide-react";
import { useId } from "react";

import { devLabel, rowOf, type Draft, type NodeSettings, type SettingKey } from "../../lib/nodeSettings";
import { Panel } from "../../ui/Panel";
import { Segmented } from "../../ui/Segmented";
import { Stepper } from "../../ui/Stepper";
import { ROWS, Row, RunsWith, meaning } from "./SettingsRows";

const MODES = [
  { value: "off", label: "Off", says: "A boost reaches the job's own processes, not always its containers." },
  { value: "on", label: "On", says: "Each new job in a slice of its own, its containers with it: a boost reaches all of it." },
];

export function Slices({ view, draft, off, busy, onEdit, drop }: {
  view: NodeSettings; draft: Draft; off: boolean; busy: boolean;
  onEdit: (change: Draft) => void; drop: (key: SettingKey) => (() => void) | undefined;
}) {
  const says = useId();
  const slices = rowOf(view, draft, "slices"), weight = rowOf(view, draft, "slice_weight");
  const range = view.choices?.slice_weight ?? { min: 10, max: 100 };
  const on = Boolean(slices.yours);
  return (
    <Panel subgrid title="Job slices" label="Job slices" icon={<Layers aria-hidden className="size-icon" />} bodyClassName={ROWS}>
      {meaning("Needs mulebox-slices on the node: mulebox setup <node> --slices")}
      <Row label="Yours" noteId={says} note={MODES.find((mode) => mode.value === (on ? "on" : "off"))?.says}>
        <Segmented label="Job slices" describedBy={says} disabled={off} value={on ? "on" : "off"}
          choices={MODES} onChange={(next) => onEdit({ slices: next === "on" })} />
      </Row>
      <Row label="Jobs weigh" note={`against your own session's 100; ${range.max} suits a node with no desktop`}>
        <Stepper value={weight.yours ?? 50} min={range.min} max={range.max} step={10} label="Jobs weigh"
          unit="point" disabled={off || !on} onChange={(next) => onEdit({ slice_weight: next })} />
      </Row>
      <RunsWith now={typeof slices.now === "boolean" ? devLabel(slices.now) : null} yours={devLabel(slices.yours)}
        mark={slices.mark ?? weight.mark} online={view.online} same={slices.now === false}
        drop={slices.mark ? drop("slices") : drop("slice_weight")} busy={busy} />
    </Panel>
  );
}
