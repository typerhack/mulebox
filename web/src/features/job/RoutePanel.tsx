// A job's transfer through the relay on its page (M27.21, the owner's pick: option C's route of
// design-system/m27/transfer-progress.html with A's meter): the dev machine, the relay and the
// node drawn as the way the bytes travel, the meter under them, and one sentence with the bytes,
// the speed, the time left and a resume. An upload of a job still arriving goes device to node;
// a finished job's kept files being fetched go node to device. When no byte comes, the leg on
// the device's side is drawn quiet: the node's own link to the relay is the one carrying the
// call, so the quiet is between the device and the relay.

import { Globe, Laptop, Route, Server, TriangleAlert, Upload, Download, type LucideIcon } from "lucide-react";

import { transferView, type TransferView } from "../../lib/transfer";
import type { Job } from "../../lib/types";
import { useMachines } from "../../state/live";
import { cx } from "../../ui/cx";
import { Panel } from "../../ui/Panel";
import { TransferMeter } from "../jobs/SendLine";

const Stop = ({ Icon, name, sub }: { Icon: LucideIcon; name: string; sub: string }) => (
  <div className="route-stop">
    <span className="route-box"><Icon aria-hidden className="size-icon" /></span>
    <b className="font-semibold text-ink-1">{name}</b><span className="text-xs text-ink-2">{sub}</span>
  </div>
);

const Leg = ({ word, quiet }: { word: string; quiet?: boolean }) => (
  <div className={cx("route-leg", quiet && "route-leg-quiet")}>
    <i />
    <span>{quiet && <TriangleAlert aria-hidden className="status-icon size-icon-s text-warning" />}{word}</span>
  </div>
);

function Sentence({ view, node }: { view: TransferView; node: string }) {
  const Icon = view.phase === "stalled" || view.phase === "dropped" ? TriangleAlert : view.up ? Upload : Download;
  const warn = view.phase === "stalled" || view.phase === "dropped";
  const did = view.up ? "arrived" : `fetched by ${view.device}`;
  const resumed = view.resumes ? ` Resumed after a drop${view.resumes > 1 ? `, ${view.resumes} times` : ""}, with nothing sent twice.` : "";
  let text: React.ReactNode;
  if (view.phase === "stalled") {
    text = <><b className="text-ink-1">No bytes for {view.quiet}.</b> <span className="num">{view.amount}</span> {did}. The link from the relay to {node} is up; the quiet is between {view.device} and the relay. It goes on from there when the device is back.</>;
  } else if (view.phase === "dropped") {
    text = <><b className="text-ink-1">The connection dropped {view.quiet} ago.</b> <span className="num">{view.amount}</span> {did}; nothing is lost, it goes on from there when {view.device} {view.up ? "sends" : "asks"} again.</>;
  } else if (view.phase === "done") {
    text = <><b className="num text-ink-1">{view.amount}</b> {did}, all of it.{resumed}</>;
  } else {
    const pace = view.phase === "started" ? ", just started, speed not known yet" : `${view.speed ? `, ${view.speed}` : ""}${view.left ? `, about ${view.left} left` : ""}`;
    text = <><b className="num text-ink-1">{view.amount}</b> {did}<span className="num">{pace}</span>.{resumed}</>;
  }
  return (
    <p className="flex items-start gap-2 text-sm text-ink-2">
      <Icon aria-hidden className={cx("mt-hair size-icon-s flex-none", warn && "status-icon text-warning")} /><span>{text}</span>
    </p>
  );
}

export function RoutePanel({ job }: { job: Job }) {
  const machines = useMachines()?.machines ?? [];
  const view = transferView(job.transfer);
  if (!view) return null;
  // The relay leads to the node that coordinates (the dashboard's host); else the job's own.
  const node = machines.find((m) => m.host)?.name ?? job.worker ?? "the node";
  const quiet = view.phase === "stalled" ? `quiet ${view.quiet}` : view.phase === "dropped" ? "dropped" : null;
  const device = <Stop Icon={Laptop} name={view.device} sub="away" />;
  const relay = <Stop Icon={Globe} name="relay" sub="moves bytes only" />;
  const home = <Stop Icon={Server} name={node} sub="at home" />;
  const near = <Leg word={quiet ?? (view.up ? "up" : "down")} quiet={Boolean(quiet)} />;
  const far = <Leg word={view.up ? "up" : "down"} />;
  return (
    <Panel title={view.up ? `Sending to ${node}` : "Fetching the kept files"} label="Transfer through the relay"
      icon={<Route aria-hidden className="size-icon-s" />} note={<span className="font-normal text-ink-2">{view.up ? "device to node" : "node to device"}</span>}>
      <div className="grid gap-3">
        <div className="route" role="img" aria-label={view.up ? `${view.device}, the relay, ${node}` : `${node}, the relay, ${view.device}`}>
          {view.up ? <>{device}{near}{relay}{far}{home}</> : <>{home}{far}{relay}{near}{device}</>}
        </div>
        <TransferMeter view={view} big />
        <Sentence view={view} node={node} />
      </div>
    </Panel>
  );
}
