// The Devices tab of the Remote access page (M27.10, page B): a row per trusted device (its trust,
// its projects, when it was last used, a chevron that opens its projects, pairing and key, and
// Revoke, asked inline first), then the revoked and expired ones, muted, with why. Revoking
// lowers exposure, so it asks no code; pairing again happens only at home.

import { ChevronDown, ChevronRight, Folder, KeyRound, Laptop, ShieldOff, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { ago, day, plural } from "../../lib/format";
import { sortDevices, trustWords, type Device, type RemoteBody } from "../../lib/remote";
import { revokeDevice } from "../../state/remote";
import { Button, IconButton } from "../../ui/Button";
import { Empty } from "../../ui/Panel";
import { Command } from "./Command";

function Under({ device, now }: { device: Device; now: number }) {
  const projects = device.projects ?? [];
  return (
    <div className="rl-under" id={`dev-${device.name}`}>
      <div className="grid content-start gap-1">
        <h4 className="text-sm font-semibold">Projects it may use from away</h4>
        {projects.length ? projects.map((name) => (
          <p key={name} className="flex items-center gap-2 text-sm"><Folder aria-hidden className="size-icon-s text-ink-2" /><code className="font-mono">{name}</code></p>
        )) : <p className="text-sm text-ink-2">None yet.</p>}
        <p className="text-sm text-ink-2">One is added with a code from your authenticator app:</p>
        <Command text={`mulebox remote projects --device ${device.name} --add <project>`} />
      </div>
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

function Row({ device, now, can }: { device: Device; now: number; can: boolean }) {
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const trust = trustWords(device, now), count = device.projects?.length ?? 0;
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <li>
      <div className="rl-row rl-dev">
        <span className="inline-flex min-w-0 items-center gap-2"><Laptop aria-hidden className="size-icon flex-none text-ink-2" /><b className="truncate font-semibold">{device.name}</b></span>
        <span className="rl-fact flex items-start gap-2 text-sm text-ink-2">
          {trust.soon ? <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />
            : <KeyRound aria-hidden className="mt-hair size-icon-s flex-none" />}
          <span className={trust.soon ? "text-ink-1" : undefined}>{trust.text}</span>
        </span>
        <span className="rl-fact inline-flex items-center gap-2 text-sm text-ink-2"><Folder aria-hidden className="size-icon-s" />{plural(count, "project")}</span>
        <span className="rl-fact num text-sm whitespace-nowrap text-ink-2">used {ago(device.last_used, now)}</span>
        <span className="rl-acts inline-flex items-center justify-end gap-2">
          <IconButton small label={`${device.name}: projects and key`} aria-expanded={open} aria-controls={`dev-${device.name}`}
            onClick={() => setOpen(!open)}><Chevron aria-hidden className="size-icon-s" /></IconButton>
          {can && <Button tone="danger" onClick={() => setAsking(true)} aria-expanded={asking}><ShieldOff aria-hidden className="size-icon-s" />Revoke</Button>}
        </span>
      </div>
      {can && asking && <RevokeAsk device={device} onKeep={() => setAsking(false)} />}
      {open && <Under device={device} now={now} />}
    </li>
  );
}

export function Devices({ body, now, can }: { body: RemoteBody; now: number; can: boolean }) {
  const { trusted, gone } = sortDevices(body.devices ?? []);
  if (!trusted.length && !gone.length) {
    return <Empty title="No device is paired yet." hint="Pair a dev machine at home: `mulebox remote pair`." />;
  }
  return (
    <section aria-label="Devices" className="grid gap-1">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-sm text-ink-2">Paired at home with <code className="font-mono text-ink-1">mulebox remote pair</code></p>
        <span className="num text-sm text-ink-2">{trusted.length} trusted{gone.length ? `, ${gone.length} no longer` : ""}</span>
      </div>
      <ul className="rl">
        {trusted.map((device) => <Row key={device.name} device={device} now={now} can={can} />)}
        {gone.map((device) => (
          <li key={device.name}>
            <div className="rl-row rl-dev gone">
              <span className="inline-flex min-w-0 items-center gap-2"><Laptop aria-hidden className="size-icon flex-none" /><b className="truncate font-medium">{device.name}</b></span>
              <span className="flex items-start gap-2 text-sm"><ShieldOff aria-hidden className="mt-hair size-icon-s flex-none" />{trustWords(device, now).text}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
