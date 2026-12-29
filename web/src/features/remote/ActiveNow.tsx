// "Active now" on the Remote access page (M27.10, page B): one row per transfer through the relay
// (the device, what it does, its project and job, the meter with the bytes of the whole, speed and
// time left), "Following a log" for a device watching jobs live, then "Connected, idle" for each
// connected device with nothing moving.

import { Download, Plug, Radio, ScrollText, TriangleAlert, Upload } from "lucide-react";

import { jobHref, shortId } from "../../lib/format";
import { activeCount, activeRows, doingOf, idleFor, logsLive, type ActiveRow } from "../../lib/remoteActive";
import { relayLink, type RemoteBody } from "../../lib/remote";
import { useQueue } from "../../state/live";
import { cx } from "../../ui/cx";
import { Resumed, TransferMeter } from "../jobs/SendLine";

function Row({ row, now }: { row: ActiveRow; now: number }) {
  if (row.kind === "watching") {
    return (
      <li className="rl-row rl-xfer">
        <b className="truncate font-semibold">{row.device}</b>
        <span className="inline-flex items-center gap-2 font-medium"><ScrollText aria-hidden className="size-icon" />Following a log</span>
        <span className="rl-span num text-sm text-ink-2">{logsLive(row.logs)}</span>
        <span />
      </li>
    );
  }
  if (row.kind === "idle") {
    return (
      <li className="rl-row rl-xfer">
        <b className="truncate font-semibold">{row.device}</b>
        <span className="inline-flex items-center gap-2 font-medium"><Plug aria-hidden className="size-icon" />Connected, idle</span>
        <span className="rl-span text-sm text-ink-2">{idleFor(row.since, now)}</span>
        <span />
      </li>
    );
  }
  const { view, job } = row;
  const quiet = view.phase === "stalled" || view.phase === "dropped";
  const Icon = quiet ? TriangleAlert : view.up ? Upload : Download;
  const more = view.phase === "stalled" ? `no bytes for ${view.quiet}`
    : view.phase === "dropped" ? `dropped ${view.quiet} ago; goes on when the device is back`
    : view.phase === "started" ? "just started, speed not known yet"
    : [view.speed, view.left && `about ${view.left} left`].filter(Boolean).join(", ");
  return (
    <li className="rl-row rl-xfer">
      <b className="truncate font-semibold">{row.device}</b>
      <span className="inline-flex items-center gap-2 font-medium">
        <Icon aria-hidden className={cx("size-icon flex-none", quiet && "status-icon text-warning")} />{doingOf(view)}
      </span>
      <span className="rl-span min-w-0 truncate text-sm text-ink-2">
        <code className="font-mono text-ink-1">{job.project ?? "-"}</code>, <a href={jobHref(job)} className="underline">job {shortId(job)}</a>
      </span>
      <span className="rl-amount num">
        <TransferMeter view={view} />
        <span>{view.amount}</span>
        <span className="rl-more">{more}{view.resumes ? <>{more ? ", " : ""}<Resumed view={view} /></> : null}</span>
      </span>
    </li>
  );
}

export function ActiveNow({ body, now }: { body: RemoteBody; now: number }) {
  const rows = activeRows(useQueue(), body);
  const relay = relayLink(body, now);
  const none = !body.away?.on ? "Remote access is off, so no device is connected through the relay."
    : relay.look === "down" ? "Nothing can connect while the relay is unreachable."
    : rows.length ? null : "No device is connected now.";
  return (
    <section aria-label="Active now" className="grid gap-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="flex items-center gap-2 text-sm font-semibold">
          <Radio aria-hidden className="size-icon-s" />Active now
          <span className="font-normal text-ink-2">{none ? "through the relay" : "one line per transfer through the relay"}</span>
        </h3>
        {!none && <span className="num text-sm text-ink-2">{activeCount(rows)}</span>}
      </div>
      {none ? <p className="py-2 text-sm text-ink-2">{none}</p>
        : <ul className="rl">{rows.map((row) => <Row key={row.kind === "transfer" ? row.job.job_id : `${row.kind}-${row.device}`} row={row} now={now} />)}</ul>}
    </section>
  );
}
