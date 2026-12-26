// A node's settings as the Settings window's search finds them: each with its name, its one
// sentence and a control of its own, bound to the same edits as its panel (state/nodeEdits.ts),
// so a setting found is changed where it is found. Only what the node reports is offered.

import type { ReactNode } from "react";

import { DAYS_RANGE, DEV_MODES, HOURS_RANGE, LATEST, ON_OFF, SLOTS_RANGE, STORAGE_DEFAULTS, memoryGb, rowOf,
         type Draft, type NodeSettings, type SettingKey } from "../../lib/nodeSettings";
import { formatKeepFree, parseKeepFree } from "../../lib/storage";
import type { Machine } from "../../lib/types";
import { Segmented } from "../../ui/Segmented";
import { Stepper } from "../../ui/Stepper";

export interface NodeCtx { view: NodeSettings; draft: Draft; machine: Machine; off: boolean; edit: (change: Draft) => void }
interface Found { key: SettingKey; cat: "nodes" | "storage"; name: string; says: (node: string) => string; control: (ctx: NodeCtx) => ReactNode }

const yours = <K extends SettingKey>(ctx: NodeCtx, key: K) => rowOf(ctx.view, ctx.draft, key).yours;
const defaults = (ctx: NodeCtx) => ({ ...STORAGE_DEFAULTS, ...ctx.view.defaults });
const step = (ctx: NodeCtx, key: SettingKey, label: string, value: number, min: number, max: number, unit: string, to: (n: number) => Draft[SettingKey] = (n) => n) => (
  <Stepper value={value} min={min} max={Math.max(min, max)} label={label} unit={unit} units={unit === "GB" ? "GB" : undefined}
    disabled={ctx.off} onChange={(next) => ctx.edit({ [key]: to(next) })} />
);
const flag = (ctx: NodeCtx, key: "auto_clean" | "docker_clean", label: string) => (
  <Segmented small label={label} disabled={ctx.off} choices={ON_OFF} value={(yours(ctx, key) ?? defaults(ctx)[key]) ? "on" : "off"}
    onChange={(next) => ctx.edit({ [key]: next === "on" })} />
);
const gb = (n: number) => `${n}GB`;

export const NODE_FOUND: Found[] = [
  { key: "slots", cat: "nodes", name: "Slots", says: () => "Jobs at once.",
    control: (ctx) => { const range = ctx.view.choices?.slots ?? SLOTS_RANGE; return step(ctx, "slots", "Slots", yours(ctx, "slots") ?? ctx.machine.slots, range.min, range.max, "slot"); } },
  { key: "dev", cat: "nodes", name: "Dev mode", says: () => "For a node you are setting up or trying out; on, it takes only jobs sent to it.",
    control: (ctx) => <Segmented small label="Dev mode" disabled={ctx.off} choices={DEV_MODES} value={yours(ctx, "dev") ? "on" : "off"} onChange={(next) => ctx.edit({ dev: next === "on" })} /> },
  { key: "boosts", cat: "nodes", name: "Boosts at once", says: () => "Boosted jobs that run side by side.",
    control: (ctx) => step(ctx, "boosts", "Boosts at once", yours(ctx, "boosts") ?? 1, 1, yours(ctx, "slots") ?? ctx.machine.slots, "boost") },
  { key: "downloads", cat: "nodes", name: "Downloads at once", says: () => "Waiting jobs that download at the same time, before they get a slot.",
    control: (ctx) => step(ctx, "downloads", "Downloads at once", yours(ctx, "downloads") ?? 2, 1, ctx.view.choices?.downloads?.max ?? 64, "download") },
  { key: "keep_cores", cat: "nodes", name: "Cores kept for you", says: () => "Room for you: whole cores jobs with a size leave free.",
    control: (ctx) => step(ctx, "keep_cores", "Cores kept for you", yours(ctx, "keep_cores") ?? 0, 0, ctx.view.choices?.keep_cores?.max ?? ctx.machine.cores ?? 1024, "core") },
  { key: "keep_memory", cat: "nodes", name: "Memory kept for you", says: () => "Room for you: whole GB of memory jobs with a size leave free.",
    control: (ctx) => step(ctx, "keep_memory", "Memory kept for you", memoryGb(yours(ctx, "keep_memory")) ?? 0, 0, ctx.view.choices?.keep_memory?.max_gb ?? 4096, "GB", gb) },
  { key: "min_free", cat: "nodes", name: "Least free space", says: (node) => `Under this, ${node} rests: a job needs room to check out and install.`,
    control: (ctx) => step(ctx, "min_free", "Least free space", memoryGb(yours(ctx, "min_free") ?? "5GB") ?? 5, ctx.view.choices?.min_free?.min_gb ?? 1, ctx.view.choices?.min_free?.max_gb ?? 1000, "GB", gb) },
  { key: "max_size", cat: "storage", name: "Space it may use", says: () => "Everything mulebox keeps on this node; past it the oldest folders are slimmed, then removed.",
    control: (ctx) => {
      const size = parseKeepFree(yours(ctx, "max_size") ?? defaults(ctx).max_size);
      return size?.unit === "GB" ? step(ctx, "max_size", "Space mulebox may use", size.amount, 1, 99999, "GB", gb) : <span className="text-sm font-medium">No limit</span>;
    } },
  { key: "keep_free", cat: "storage", name: "Disk floor", says: () => "Free space the disk itself keeps; mulebox cleans up early under it.",
    control: (ctx) => {
      const share = parseKeepFree(yours(ctx, "keep_free") ?? defaults(ctx).keep_free) ?? { amount: 10, unit: "%" as const };
      return (
        <span className="inline-flex items-center gap-2">
          {step(ctx, "keep_free", "Disk floor", share.amount, 1, share.unit === "%" ? ctx.view.choices?.keep_free?.max_share ?? 90 : 99999,
                share.unit === "%" ? "percent" : "GB", (amount) => formatKeepFree({ amount, unit: share.unit }))}
          <span className="text-ink-2">{share.unit}</span>
        </span>
      );
    } },
  { key: "unused_days", cat: "storage", name: "Unused branch folders", says: () => "A branch folder goes after this many days with no job.",
    control: (ctx) => { const r = ctx.view.choices?.unused_days ?? DAYS_RANGE; return step(ctx, "unused_days", "Days a branch folder may go unused", yours(ctx, "unused_days") ?? defaults(ctx).unused_days, r.min, r.max, "day"); } },
  { key: "slim_hours", cat: "storage", name: "Slim idle folders", says: () => "Hours before an idle branch folder loses what git ignores in it; 0 never slims.",
    control: (ctx) => { const r = ctx.view.choices?.slim_hours ?? HOURS_RANGE; return step(ctx, "slim_hours", "Hours before an idle branch folder is slimmed", yours(ctx, "slim_hours") ?? defaults(ctx).slim_hours, r.min, r.max, "hour"); } },
  { key: "keep_latest", cat: "storage", name: "Latest folder", says: () => "What happens to each project's most recent folder.",
    control: (ctx) => <Segmented small label="Latest folder" disabled={ctx.off} choices={LATEST} value={(yours(ctx, "keep_latest") ?? defaults(ctx).keep_latest) ? "keep" : "remove"} onChange={(next) => ctx.edit({ keep_latest: next === "keep" })} /> },
  { key: "auto_clean", cat: "storage", name: "Clean up on its own", says: () => "Whether the node removes what the rules allow.", control: (ctx) => flag(ctx, "auto_clean", "Clean up on its own") },
  { key: "docker_clean", cat: "storage", name: "Clean Docker too", says: () => "Build cache and images, never volumes.", control: (ctx) => flag(ctx, "docker_clean", "Clean Docker too") },
  { key: "idle_days", cat: "storage", name: "Idle projects", says: () => "Days with no job before a project gets a suggestion to clean it, never a removal.",
    control: (ctx) => { const r = ctx.view.choices?.idle_days ?? DAYS_RANGE; return step(ctx, "idle_days", "Days before an idle project gets a suggestion", yours(ctx, "idle_days") ?? defaults(ctx).idle_days, r.min, r.max, "day"); } },
];
