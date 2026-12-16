// A node's settings in the Settings window (the user's pick, "Suggested and yours"): Nodes holds
// what it takes on (slots, priority, dev mode, boosts, room for you, the least free space) and
// what it reports; Storage how it keeps its disk in check. The edits wait for the window's Save
// (state/nodeEdits.ts); a saved change is pending until the node takes it, with "Drop it" on each
// setting. With the dashboard's controls off, or a node on an older mulebox, it only shows.

import { Clock, Lock, OctagonAlert, RotateCcw, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { asSuggested, type Draft, type SettingKey } from "../../lib/nodeSettings";
import { KEYS_OF } from "../../lib/settingsCats";
import type { Machine } from "../../lib/types";
import { dropNode, editNode, useNodeEdit } from "../../state/nodeEdits";
import { useStorage } from "../../state/storage";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { cx } from "../../ui/cx";
import { LeastFree } from "../machines/LeastFree";
import { SettingsRows } from "../machines/SettingsRows";
import { StorageSettings } from "../machines/StorageSettings";

type Tone = "calm" | "warning" | "danger";
const TONES: Record<Tone, [string, string]> = {
  calm: ["border-line-strong bg-surface-2", "text-queued"],
  warning: ["border-warning bg-warning-soft", "text-warning"],
  danger: ["border-danger bg-failed-soft", "text-danger"],
};

function Strip({ tone, icon: Icon, alert, action, children }:
               { tone: Tone; icon: typeof Lock; alert?: boolean; action?: ReactNode; children: ReactNode }) {
  return (
    <div role={alert ? "alert" : "status"}
      className={cx("flex flex-wrap items-start gap-x-3 gap-y-2 rounded-m border px-3 py-2", TONES[tone][0])}>
      <Icon aria-hidden className={cx("status-icon mt-px size-icon", TONES[tone][1])} />
      <p className="min-w-0 flex-1 basis-col-s">{children}</p>
      {action}
    </div>
  );
}

// Only this category's settings, of mulebox's suggestion.
const suggestedFor = (cat: "nodes" | "storage", all: Draft): Draft =>
  Object.fromEntries(Object.entries(all).filter(([key]) => (KEYS_OF[cat] as readonly string[]).includes(key))) as Draft;

export function NodePane({ cat, machine }: { cat: "nodes" | "storage"; machine: Machine }) {
  const name = machine.name;
  const { view, draft, problem, busy } = useNodeEdit(name);
  const report = useStorage().body?.nodes.find((node) => node.node === name)?.report ?? null;
  if (!view) return <p className="text-ink-2">{problem ? `The settings could not be read. ${problem.text}` : "Reading the node's settings"}</p>;
  const locked = !view.editable || !view.applies;
  const onEdit = (change: Draft) => editNode(name, change);
  const onDrop = (key: SettingKey) => dropNode(name, key);
  const waits = view.pending && Object.keys(view.pending).length > 0;
  return (
    <div className="grid gap-3">
      {problem?.read && <Strip tone="danger" icon={OctagonAlert} alert><strong className="font-semibold">{problem.text}</strong></Strip>}
      {!view.editable && (
        <Strip tone="calm" icon={Lock}>
          <strong className="font-semibold">Read only: this dashboard's controls are off.</strong>{" "}
          <WithCode text={`Change it from a dev machine: \`mulebox machine config ${name} --slots 3\`.`} />
        </Strip>
      )}
      {!view.applies && (
        <Strip tone="warning" icon={TriangleAlert}>
          <strong className="font-semibold">
            {name} runs an older mulebox{view.version ? ` (${view.version})` : ""} that takes no settings from afar.
          </strong>{" "}
          <WithCode text={`Upgrade it first: \`mulebox setup ${name}\`.`} />
        </Strip>
      )}
      {view.error && (
        <Strip tone="danger" icon={OctagonAlert} alert
          action={view.editable && <Button disabled={busy} onClick={() => dropNode(name)}>Drop the change</Button>}>
          <strong className="font-semibold">{name} could not take the change.</strong>{" "}
          {view.error.replace(/\.$/, "")}. It stays pending until you save another value or drop it.
        </Strip>
      )}
      {waits && !view.error && !view.online && (
        <Strip tone="calm" icon={Clock}>
          <strong className="font-semibold">{name} is offline.</strong> It takes the pending change when it is back.
        </Strip>
      )}
      {!locked && (
        <Button tone="ghost" className="justify-self-start" disabled={busy} onClick={() => onEdit(suggestedFor(cat, asSuggested(view)))}>
          <RotateCcw aria-hidden className="size-icon-s" />All as suggested
        </Button>
      )}
      {cat === "nodes" ? (
        <SettingsRows machine={machine} view={view} draft={draft} locked={locked} busy={busy} onEdit={onEdit} onDrop={onDrop}>
          <LeastFree machine={machine} view={view} draft={draft} locked={locked} busy={busy} onEdit={onEdit} onDrop={onDrop} />
        </SettingsRows>
      ) : (
        <StorageSettings view={view} draft={draft} report={report} locked={locked} busy={busy} onEdit={onEdit} onDrop={onDrop} />
      )}
    </div>
  );
}
