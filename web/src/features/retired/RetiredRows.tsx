// Retirements as rows (docs/design-system/m33/retired.html, option A, Storage's Retired tab):
// the project and why, who retired it and when, what was freed and on which node, its jobs in
// History, and Bring back. Each node's part is said as it stands: freed, waiting for the node,
// or not done there; only what a node said it freed is counted. A retirement that ended (the
// Retired page lists them too) says how it was brought back in place of the button.

import { ArchiveRestore, Bot, CircleCheck, Clock, Monitor, SquareTerminal, Timer, TriangleAlert, type LucideIcon } from "lucide-react";
import { useState } from "react";

import { bytes, dayTime, plural } from "../../lib/format";
import { historyHash } from "../../lib/history";
import { endedText, extrasText, leftText, nodeWords, whoOf, type Retirement, type WhoKind } from "../../lib/retired";
import { say } from "../../state/notices";
import { bringBack } from "../../state/retired";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";

const WHO_ICON: Record<WhoKind, LucideIcon> = { agent: Bot, dashboard: Monitor, terminal: SquareTerminal, auto: Timer };
const TONE = { passed: "text-passed", queued: "text-queued", warning: "text-warning", quiet: "text-ink-2" };
const NODE_ICON = { passed: CircleCheck, queued: Clock, warning: TriangleAlert, quiet: Clock };

export function Who({ origin, by, at, now }: Pick<Retirement, "origin" | "by"> & { at: number; now: number }) {
  const who = whoOf(origin, by), Icon = WHO_ICON[who.kind];
  return (
    <span className="inline-flex min-w-0 items-start gap-1 text-sm text-ink-2">
      <Icon aria-hidden className="mt-hair size-icon-s flex-none" />
      <span>{who.text}, <span className="num">{dayTime(at, now)}</span></span>
    </span>
  );
}

function Back({ project }: { project: string }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    const failed = await bringBack(project);
    setBusy(false);
    setProblem(failed);
    if (!failed) say({ head: `Brought ${project} back.`, rest: "It is in every view again and starts cold: nothing is on disk until its next job." });
  };
  return (
    <span className="grid justify-items-start gap-1">
      <Button disabled={busy} onClick={() => void go()}><ArchiveRestore aria-hidden className="size-icon-s" />{busy ? "Bringing back" : "Bring back"}</Button>
      {problem && <span role="alert" className="text-sm font-medium">{problem}</span>}
    </span>
  );
}

export function RetiredRow({ r, now, editable }: { r: Retirement; now: number; editable: boolean }) {
  const extras = extrasText(r), ended = endedText(r);
  return (
    <li className={cx("ret-row", ended && "text-ink-2")}>
      <div>
        <p className="font-semibold text-ink-1 wrap-anywhere">{r.project}</p>
        <p className="text-sm text-ink-2 wrap-anywhere">{r.why ? `"${r.why}"` : "No reason given"}</p>
      </div>
      <div><Who origin={r.origin} by={r.by} at={r.at} now={now} /></div>
      <div>
        <p className="text-sm"><b className="num font-semibold text-ink-1">{bytes(r.freed)}</b> <span className="text-ink-2">freed</span>
          {extras && <span className="text-ink-2">, with {extras}</span>}</p>
        <ul className="grid gap-1">
          {r.nodes.map((part) => {
            const said = nodeWords(part), Icon = NODE_ICON[said.tone];
            return (
              <li key={part.node} className="inline-flex items-start gap-1 text-sm text-ink-2">
                <Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", TONE[said.tone])} />{said.text}
              </li>
            );
          })}
          {(r.ended_at === null ? r.left ?? [] : []).map((e) => (
            <li key={`${e.what}:${e.job_id ?? ""}`} className="inline-flex items-start gap-1 text-sm text-ink-2">
              <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />{leftText(e)}
            </li>
          ))}
        </ul>
        <a className="text-sm font-medium underline" href={historyHash({ project: r.project, period: "all" })}>{plural(r.jobs, "job")} in History</a>
      </div>
      {ended ? (
        <p className="text-sm text-ink-2">{ended}{r.ended_at !== null && <>, <span className="num">{dayTime(r.ended_at, now)}</span></>}</p>
      ) : editable ? <Back project={r.project} /> : <span />}
    </li>
  );
}

export function RetiredRows({ list, now, editable }: { list: Retirement[]; now: number; editable: boolean }) {
  return <ul className="ret-rows">{list.map((r) => <RetiredRow key={r.id} r={r} now={now} editable={editable} />)}</ul>;
}
