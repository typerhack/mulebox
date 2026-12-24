// The Light jobs category of the Settings window (M16.18): each node's switch on top, then the jobs
// mulebox runs as light by what their runs used, each with a switch to make it always take a slot,
// then those still measured and those that need a slot, with why. A job opened from its three dots
// stands first. Every switch waits for the window's Save (state/lightEdits.ts).

import { EyeOff, Feather, Hourglass, TriangleAlert, type LucideIcon } from "lucide-react";
import { useId, type ReactNode } from "react";

import { tokenStore } from "../../lib/api";
import { bytes, duration } from "../../lib/format";
import { keyOf, type LightJob, type LightName, type LightNode } from "../../lib/light";
import { useStore } from "../../lib/store";
import { discardLight, lightMeanwhile, lightNow, setLightJob, setLightNode, useLight } from "../../state/lightEdits";
import { Button } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
import { LightChanges } from "./LightChanges";

const ICONS: Record<string, LucideIcon> = { light: Feather, busy: TriangleAlert, unseen: EyeOff, counting: Hourglass, no_workflow: EyeOff };

interface RowProps { name: ReactNode; Icon?: LucideIcon; tone?: string; says: ReactNode; on?: boolean; can?: boolean; onChange?: (on: boolean) => void }

function Row({ name, Icon, tone, says, on, can, onChange }: RowProps) {
  const id = useId();
  return (
    <li className="light-row">
      <div className="grid min-w-0 gap-hair">
        <span id={id} className="min-w-0 break-words">{name}</span>
        <p id={`${id}-says`} className="flex min-w-0 items-start gap-1 text-sm text-ink-2">
          {Icon && <Icon aria-hidden className={`mt-hair size-icon-s flex-none ${tone ?? ""}`} />}<span className="min-w-0 break-words">{says}</span>
        </p>
      </div>
      {onChange && <Switch checked={Boolean(on)} disabled={!can} labelledBy={id} describedBy={`${id}-says`} onChange={onChange} />}
    </li>
  );
}

const Name = ({ of }: { of: LightName }) => (
  <><b className="font-semibold">{of.project.replace("__", "/")}</b> <span className="text-ink-3">/</span> {of.job}
    {of.kind === "runner" && <span className="text-sm text-ink-2"> GitHub, {of.workflow}</span>}</>
);

function nodeSays(node: LightNode, on: boolean): string {
  if (!node.can) return "Cannot have one: its jobs do not run in slices of their own, or it is in another place.";
  return on ? "One light job at a time, while the memory it needs is free. Never beside a boosted job or a hold."
            : "Off. Its jobs all take a slot.";
}

const figures = (job: LightJob) => [typeof job.cores === "number" && `at most ${job.cores.toFixed(1)} cores on average`,
  typeof job.memory === "number" && bytes(job.memory), typeof job.usual_s === "number" && `usually ${duration(job.usual_s)}`].filter(Boolean).join(", ");

const ranFor = (job: LightJob, days: number) => (job.held_s ? ` Ran for ${duration(job.held_s)} in the last ${days} days.` : "");

// A job with a switch: what it does now, and on what grounds.
const lightSays = (job: LightJob, on: boolean, days: number) => (
  <><b className="font-semibold text-ink-1">{on ? (job.light ? "Beside the slots." : "Left to its runs:") : "Always takes a slot."}</b>{" "}
    {job.light ? `Last ${job.need} runs: ${figures(job)}.${ranFor(job, days)}` : `${job.text}.`}</>
);

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="grid gap-2"><h4 className="text-sm font-semibold text-ink-2">{title}</h4>{children}</section>
);

export function LightPane({ part }: { part?: string }) {
  const state = useLight();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  const { body, problem } = state;
  if (!body) return <p role={problem ? "alert" : "status"} className="text-ink-2">{problem ?? "Loading"}</p>;
  const now = lightNow(state);
  // The job whose three dots opened this comes first in its list, the exceptions last.
  const lead = [...body.jobs].sort((a, b) => Number(keyOf(b) === part) - Number(keyOf(a) === part) || Number(a.slot) - Number(b.slot));
  const light = lead.filter((job) => job.light || job.slot);
  const counting = lead.filter((job) => !light.includes(job) && job.code === "counting");
  const heavy = lead.filter((job) => !light.includes(job) && job.code !== "counting");
  const plain = (job: LightJob) => (
    <Row key={keyOf(job)} name={<Name of={job} />} Icon={ICONS[job.code] ?? Hourglass} says={`${job.text[0].toUpperCase()}${job.text.slice(1)}.`} />
  );
  return (
    <div className="grid gap-5">
      {problem && <p role="alert" className="text-sm font-medium">{problem}</p>}
      {lightMeanwhile(state) && (
        <div role="alert" className="mir-alone">
          <span><b>Changed meanwhile.</b> Your changes started from the lists as they were, so Save would be refused. Drop them to see the lists as they are now, then make them again.</span>
          <Button className="flex-none" onClick={discardLight}>Drop my changes</Button>
        </div>
      )}
      <Part title="The light place, per node">
        {body.nodes.length ? (
          <ul className="light-rows">
            {body.nodes.map((node) => {
              const on = node.can && !now.off.includes(node.name);
              return <Row key={node.name} name={<b className="font-semibold">{node.name}</b>} says={nodeSays(node, on)} on={on}
                can={can && node.can} onChange={(next) => setLightNode(node.name, next)} />;
            })}
          </ul>
        ) : <p className="text-sm text-ink-2">No node has checked in yet.</p>}
      </Part>
      <Part title="Beside the slots">
        {light.length
          ? <ul className="light-rows">{light.map((job) => {
              const key = keyOf(job), on = !now.slots.includes(key);
              return <Row key={key} name={<Name of={job} />} Icon={ICONS[job.code] ?? Hourglass} says={lightSays(job, on, body.days)} on={on} can={can}
                onChange={(next) => setLightJob(key, next)} />;
            })}</ul>
          : <p className="text-sm text-ink-2">None found yet. A job is judged once {body.need} of its passed runs were measured.</p>}
      </Part>
      {counting.length > 0 && <Part title="Still measured"><ul className="light-rows">{counting.map(plain)}</ul></Part>}
      {heavy.length > 0 && <Part title="Need a slot"><ul className="light-rows">{heavy.map(plain)}</ul></Part>}
      <Part title="Changes"><LightChanges changes={body.changes} now={body.now} /></Part>
    </div>
  );
}
