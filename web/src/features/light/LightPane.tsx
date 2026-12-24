// The Light jobs category of the Settings window (M16.18, the owner's pick: option 2 of part 4 of
// docs/design-system/m16/light-place.html): each node's switch on top, then the jobs the owner
// named with how they did, then the jobs whose figures would fit with how long each held a slot.
// A job opened from its three dots stands first, named or not. Every switch waits for the
// window's Save (state/lightEdits.ts).

import { EyeOff, Feather, Hourglass, Lightbulb, TriangleAlert, type LucideIcon } from "lucide-react";
import { useId, type ReactNode } from "react";

import { tokenStore } from "../../lib/api";
import { bytes, duration } from "../../lib/format";
import { keyOf, nameOf, type LightJob, type LightName, type LightNode } from "../../lib/light";
import { useStore } from "../../lib/store";
import { discardLight, lightMeanwhile, lightNow, setLightJob, setLightNode, useLight } from "../../state/lightEdits";
import { Button } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
import { LightChanges } from "./LightChanges";

const ICONS: Record<string, LucideIcon> = { light: Feather, busy: TriangleAlert, unseen: EyeOff, counting: Hourglass, no_workflow: EyeOff };

interface RowProps { name: ReactNode; Icon?: LucideIcon; tone?: string; says: ReactNode; on: boolean; can: boolean; onChange: (on: boolean) => void }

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
      <Switch checked={on} disabled={!can} labelledBy={id} describedBy={`${id}-says`} onChange={onChange} />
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

// A named job: whether it runs as light and why, in the coordinator's words.
const namedSays = (job: LightJob) => (
  <><b className="font-semibold text-ink-1">{job.light ? "Runs as light." : "Takes a slot:"}</b>{" "}
    {job.light ? `Last ${job.need} runs: ${figures(job)}.` : `${job.text}.`}</>
);

function fitSays(job: LightJob, days: number): string {
  const held = job.held_s ? ` Held a slot for ${duration(job.held_s)} in the last ${days} days.` : "";
  return `${job.light ? `Would fit: ${figures(job)}.` : `May fit: ${job.text}, ${figures(job)}.`}${held}`;
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="grid gap-2"><h4 className="text-sm font-semibold text-ink-2">{title}</h4>{children}</section>
);

export function LightPane({ part }: { part?: string }) {
  const state = useLight();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  const { body, problem } = state;
  if (!body) return <p role={problem ? "alert" : "status"} className="text-ink-2">{problem ?? "Loading"}</p>;
  const now = lightNow(state);
  const known = [...body.jobs, ...body.fits];
  const asked = part ? nameOf(part) : null;
  const stranger = asked && !known.some((job) => keyOf(job) === part) ? asked : null;
  // The job whose three dots opened this comes first in its list.
  const lead = <T extends LightJob>(jobs: T[]) => [...jobs].sort((a, b) => Number(keyOf(b) === part) - Number(keyOf(a) === part));
  const row = (job: LightName, says: ReactNode, Icon: LucideIcon, tone?: string) => (
    <Row key={keyOf(job)} name={<Name of={job} />} Icon={Icon} tone={tone} says={says} can={can}
      on={now.jobs.includes(keyOf(job))} onChange={(on) => setLightJob(keyOf(job), on)} />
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
              const on = now.nodes.includes(node.name);
              return <Row key={node.name} name={<b className="font-semibold">{node.name}</b>} says={nodeSays(node, on)} on={on}
                can={can && (node.can || on)} onChange={(next) => setLightNode(node.name, next)} />;
            })}
          </ul>
        ) : <p className="text-sm text-ink-2">No node has checked in yet.</p>}
      </Part>
      {stranger && (
        <Part title="The job you opened">
          <ul className="light-rows">{row(stranger, "Not enough is known of it yet. Named, it takes a slot until its last 5 runs are measured and light.", Hourglass)}</ul>
        </Part>
      )}
      <Part title="Jobs you named">
        {body.jobs.length
          ? <ul className="light-rows">{lead(body.jobs).map((job) => row(job, namedSays(job), ICONS[job.code] ?? Hourglass, job.code === "busy" ? "status-icon text-warning" : undefined))}</ul>
          : <p className="text-sm text-ink-2">None yet. Turn one on below, or use "Run as a light job" in a job's three dots.</p>}
      </Part>
      <Part title={`Would fit, from the last ${body.days} days`}>
        {body.fits.length
          ? <ul className="light-rows">{lead(body.fits).map((job) => row(job, fitSays(job, body.days), job.light ? Lightbulb : Hourglass))}</ul>
          : <p className="text-sm text-ink-2">No other job of a minute or more hardly uses its node.</p>}
      </Part>
      <Part title="Changes"><LightChanges changes={body.changes} now={body.now} /></Part>
    </div>
  );
}
