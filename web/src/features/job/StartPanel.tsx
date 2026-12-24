// A waiting job's page: when it starts and what would start it sooner (M16.13, option A of
// docs/design-system/m16/start-estimate.html). The start and the end as figures beside the usual
// time and the wait; a run likely to be cancelled leads with the warning; then every choice the
// node gives, each with what it would change and its button. Another node and GitHub's runners
// are not actions this page has: one copies the flag to send it again, the other opens the guide.

import { Cloud, Copy, ExternalLink, Server, TriangleAlert, Zap, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { controlJob, problemText, tokenStore } from "../../lib/api";
import { choiceText, inAbout, startView } from "../../lib/estimate";
import { WAITING, duration } from "../../lib/format";
import { useStore } from "../../lib/store";
import type { Choice, Job } from "../../lib/types";
import { useNodeNow, useQueue } from "../../state/live";
import { sayBoost } from "../../state/boost";
import { Button, LinkButton } from "../../ui/Button";
import { copyText } from "../../ui/Copy";
import { Panel } from "../../ui/Panel";

const ICONS: Record<string, LucideIcon> = { boost: Zap, elsewhere: Server, github: Cloud };
const GUIDE = "https://typerhack.github.io/mulebox/github-runners.html";

function ChoiceRow({ job, choice, now }: { job: Job; choice: Choice; now: number }) {
  const token = useStore(tokenStore);
  const [said, setSaid] = useState<string | null>(null);
  const words = choiceText(choice, now);
  if (!words) return null;
  const Icon = ICONS[choice.kind] ?? Zap;
  const boost = async () => {
    setSaid(null);
    try {
      sayBoost(job, await controlJob(job.job_id, "boost"));
    } catch (failure) {
      setSaid(`Not boosted. ${problemText(failure)}`);
    }
  };
  return (
    <li className="start-choice">
      <Icon aria-hidden className="mt-hair size-icon flex-none" />
      <div className="min-w-0"><b className="font-semibold">{words.name}</b><p className="text-sm text-ink-2">{words.gives}</p>
        {said && <p role="alert" className="text-sm font-medium">{said}</p>}</div>
      {choice.kind === "boost" && token && <Button onClick={() => void boost()}><Zap aria-hidden className="size-icon-s" />Boost</Button>}
      {choice.kind === "elsewhere" && (
        <Button onClick={() => void copyText(`--on ${choice.node}`)}><Copy aria-hidden className="size-icon-s" />Copy --on {choice.node}</Button>
      )}
      {choice.kind === "github" && (
        <LinkButton href={GUIDE} target="_blank" rel="noopener noreferrer"><ExternalLink aria-hidden className="size-icon-s" />How runners work</LinkButton>
      )}
    </li>
  );
}

export function StartPanel({ job, live }: { job: Job; live: Job | null }) {
  const now = useNodeNow();
  const queue = useQueue();
  const est = live?.estimate;
  if (!WAITING.has(job.state) || !est) return null;
  const view = startView(est, now, queue ? [...queue.running, ...queue.queued] : []);
  if (!view) return null;
  const end = typeof est.end_at === "number" ? inAbout(Math.max(0, est.end_at - now)) : null;
  const choices = job.boost ? (est.choices ?? []).filter((c) => c.kind !== "boost") : est.choices ?? [];
  const usual = live?.usual_s;
  return (
    <div className="start-panels">
      {view.cancel && (
        <p role="status" className="start-warn">
          <TriangleAlert aria-hidden className="status-icon size-icon flex-none text-warning" />
          <span><b className="font-semibold">Likely to be cancelled by GitHub.</b> Its limit counts from when it was sent; it would be {view.cancel}.</span>
        </p>
      )}
      <Panel title="When it starts" label="When it starts">
        <dl className="start-figs">
          <div><dt>Starts in about</dt><dd className="num">{view.figure ?? "not known"}</dd></div>
          <div><dt>Done in about</dt><dd className="num">{view.figure === null || view.paused || view.freeing ? "not known" : end ?? "not known"}</dd></div>
          <div><dt>Usually runs</dt><dd className="num">{typeof usual === "number" ? duration(usual) : "none yet"}</dd></div>
        </dl>
        {view.figure === null && view.unknown && <p className="px-3 pb-3 text-sm text-ink-2">Not known: {view.unknown}.</p>}
        {view.waits && <p className="px-3 pb-3 text-sm text-ink-2">{view.waits.replace("starts", "Starts")}.</p>}
        {view.figure !== null && !end && !view.paused && <p className="px-3 pb-3 text-sm text-ink-2">Its end is not known: too few runs to time it yet.</p>}
      </Panel>
      {choices.length > 0 && (
        <Panel title="Start sooner" label="Start sooner">
          <ul className="grid gap-2 px-3 pb-3">{choices.map((c) => <ChoiceRow key={`${c.kind}-${c.node ?? ""}`} job={job} choice={c} now={now} />)}</ul>
        </Panel>
      )}
    </div>
  );
}
