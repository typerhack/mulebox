// The Devices tab of the Remote access page (M27.10, page B): a row per trusted device (its trust,
// its projects, when it was last used, a chevron that opens its projects (DeviceProjects: added,
// taken off and allowed compose from here), pairing and key, and
// Revoke, asked inline first), then the revoked and expired ones, muted, with why. Revoking
// lowers exposure, so it asks no code; pairing again happens only at home. Nodes in other places
// (M27.11) are listed the same way under their own head: the projects they may run, no compose.

import { ChevronDown, ChevronRight, Folder, KeyRound, Laptop, Server, ShieldOff, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { ago, day, plural } from "../../lib/format";
import { sortDevices, trustWords, type Device, type KnownProject, type RemoteBody } from "../../lib/remote";
import { revokeDevice } from "../../state/remote";
import { Button, IconButton } from "../../ui/Button";
import { Empty } from "../../ui/Panel";
import { DeviceProjects } from "./DeviceProjects";

interface One { device: Device; known: KnownProject[]; now: number; can: boolean; node?: boolean }

function Under({ device, known, now, can, node }: One) {
  return (
    <div className="rl-under" id={`dev-${device.name}`}>
      <DeviceProjects device={device} known={known} can={can} now={now} node={node} />
      <div className="grid content-start gap-1 text-sm text-ink-2">
        <h4 className="font-semibold text-ink-1">Pairing</h4>
        {device.paired_at && <p>Paired {day(device.paired_at, now)} at home.</p>}
        {device.short && <p>Key <code className="font-mono text-ink-1">{device.short}</code></p>}
        {device.fingerprint && <p className="font-mono text-xs break-all">{device.fingerprint}</p>}
      </div>
    </div>
  );
}

function RevokeAsk({ device, onKeep }: { device: Device; onKeep: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    const refused = await revokeDevice(device.name);
    setBusy(false);
    setProblem(refused);
  };
  return (
    <div className="rl-ask" role="group" aria-label={`Revoke ${device.name}`}>
      <p className="text-sm"><b className="font-semibold">Revoke {device.name}?</b>{" "}
        <span className="text-ink-2">It is refused at once: its sessions close and what it uploads stops. It can be paired again only at home.</span></p>
      <div className="flex flex-wrap gap-2">
        <Button onClick={onKeep} disabled={busy}>Keep device</Button>
        <Button tone="danger" onClick={() => void go()} disabled={busy}><ShieldOff aria-hidden className="size-icon-s" />Revoke now</Button>
      </div>
      {problem && <p role="alert" className="text-sm text-ink-1">{problem}</p>}
    </div>
  );
}

function Row({ device, known, now, can, node }: One) {
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const trust = trustWords(device, now), count = device.projects?.length ?? 0, compose = device.compose?.length ?? 0;
  const Kind = node ? Server : Laptop, Chevron = open ? ChevronDown : ChevronRight;
  return (
    <li>
      <div className="rl-row rl-dev">
        <span className="inline-flex min-w-0 items-center gap-2"><Kind aria-hidden className="size-icon flex-none text-ink-2" /><b className="truncate font-semibold">{device.name}</b></span>
        <span className="rl-fact flex items-start gap-2 text-sm text-ink-2">
          {trust.soon ? <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />
            : <KeyRound aria-hidden className="mt-hair size-icon-s flex-none" />}
          <span className={trust.soon ? "text-ink-1" : undefined}>{trust.text}</span>
        </span>
        <span className="rl-fact inline-flex items-center gap-2 text-sm text-ink-2"><Folder aria-hidden className="size-icon-s" />{plural(count, "project")}{compose ? `, compose for ${compose}` : ""}</span>
        <span className="rl-fact num text-sm whitespace-nowrap text-ink-2">used {ago(device.last_used, now)}</span>
        <span className="rl-acts inline-flex items-center justify-end gap-2">
          <IconButton small label={`${device.name}: projects and key`} aria-expanded={open} aria-controls={`dev-${device.name}`}
            onClick={() => setOpen(!open)}><Chevron aria-hidden className="size-icon-s" /></IconButton>
          {can && <Button tone="danger" onClick={() => setAsking(true)} aria-expanded={asking}><ShieldOff aria-hidden className="size-icon-s" />Revoke</Button>}
        </span>
      </div>
      {can && asking && <RevokeAsk device={device} onKeep={() => setAsking(false)} />}
      {open && <Under device={device} known={known} now={now} can={can} node={node} />}
    </li>
  );
}

function List({ title, how, rows, body, now, can, node }: { title: string; how: string; rows: Device[]; body: RemoteBody; now: number; can: boolean; node?: boolean }) {
  const { trusted, gone } = sortDevices(rows), Kind = node ? Server : Laptop;
  return (
    <section aria-label={title} className="grid gap-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-sm text-ink-2"><b className="font-semibold text-ink-1">{title}</b> paired at home with <code className="font-mono text-ink-1">{how}</code></p>
        <span className="num text-sm text-ink-2">{trusted.length} trusted{gone.length ? `, ${gone.length} no longer` : ""}</span>
      </div>
      <ul className="rl">
        {trusted.map((device) => <Row key={device.name} device={device} known={body.known ?? []} now={now} can={can} node={node} />)}
        {gone.map((device) => (
          <li key={`${device.name}-${device.paired_at}`}>
            <div className="rl-row rl-dev gone">
              <span className="inline-flex min-w-0 items-center gap-2"><Kind aria-hidden className="size-icon flex-none" /><b className="truncate font-medium">{device.name}</b></span>
              <span className="flex items-start gap-2 text-sm"><ShieldOff aria-hidden className="mt-hair size-icon-s flex-none" />{trustWords(device, now).text}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Devices({ body, now, can }: { body: RemoteBody; now: number; can: boolean }) {
  const devices = body.devices ?? [], nodes = body.nodes ?? [];
  if (!devices.length && !nodes.length) {
    return <Empty title="No device is paired yet." hint="Pair a dev machine at home: `mulebox remote pair`." />;
  }
  return (
    <div className="grid gap-5">
      {devices.length > 0 && <List title="Dev machines" how="mulebox remote pair" rows={devices} body={body} now={now} can={can} />}
      {nodes.length > 0 && <List title="Nodes in other places" how="mulebox remote add-node" rows={nodes} body={body} now={now} can={can} node />}
    </div>
  );
}
