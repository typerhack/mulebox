// The Devices tab of the node's own Remote access page (M27.10; laid out anew in M36, option C of
// docs/design-system/m36/permission.html): the trusted dev machines and nodes in other places in a
// list, the chosen one's facts and projects beside it (ProjectList). Revoked and expired ones are
// in DeviceHistory. Revoking lowers exposure, so it asks no code; pairing again happens only at home.

import { KeyRound, Laptop, Server, ShieldOff, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { mayWords, projectRows } from "../../lib/deviceProjects";
import { ago, day } from "../../lib/format";
import { connected, sortDevices, trustWords, type Device, type FarNode, type RemoteBody } from "../../lib/remote";
import { revokeDevice, setCompose, setProjects } from "../../state/remote";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { Empty } from "../../ui/Panel";
import { Tip } from "../../ui/Tip";
import { CodeAsk } from "./CodeAsk";
import { Command } from "./Command";
import { DeviceList, PaneHead, type DeviceItem } from "./DeviceList";
import { ProjectList } from "./ProjectList";
import { RelayPick } from "./WhoUses";

export function Trust({ device, now }: { device: Device; now: number }) {
  const trust = trustWords(device, now);
  return (
    <span className="inline-flex items-start gap-1">
      {trust.soon && <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />}
      <span className={trust.soon ? "text-ink-1" : undefined}>{trust.text}</span>
    </span>
  );
}

export function Key({ device }: { device: Device }) {
  if (!device.short) return null;
  return (
    <Tip text={device.fingerprint ?? device.short}>
      <span tabIndex={0} className="inline-flex items-center gap-1"><KeyRound aria-hidden className="size-icon-s" />Key <code className="font-mono text-ink-1">{device.short}</code></span>
    </Tip>
  );
}

function Pane({ device, body, now, can, node }: { device: Device; body: RemoteBody; now: number; can: boolean; node?: boolean }) {
  const [asking, setAsking] = useState(false);
  const mine = device.projects ?? [], compose = device.compose ?? [];
  return (
    <>
      <PaneHead icon={node ? Server : Laptop} name={device.name}
        facts={<><span>Last used {ago(device.last_used, now)}</span><Trust device={device} now={now} />
          {device.paired_at && <span>Paired {day(device.paired_at, now)} at home</span>}<Key device={device} /></>}>
        {can && !asking && <Button tone="danger" onClick={() => setAsking(true)}><ShieldOff aria-hidden className="size-icon-s" />Revoke</Button>}
      </PaneHead>
      {body.relays && body.relays.length > 1 && <RelayPick device={device} relays={body.relays} can={can} />}
      {asking && (
        <CodeAsk danger title={`Revoke ${device.name}?`} keep="Keep device" go={() => revokeDevice(device.name)} onKeep={() => setAsking(false)}
          means="It is refused at once: its sessions close and what it uploads stops. It can be paired again only at home."
          action={<><ShieldOff aria-hidden className="size-icon-s" />Revoke now</>} />
      )}
      <ProjectList device={device.name} rows={projectRows(device, body.known ?? [], now, node)} many node={node} used={node ? "Last run" : "Used from away"}
        use={can ? { on: (names, code) => setProjects(device.name, [...mine, ...names], code), off: (name) => setProjects(device.name, mine.filter((one) => one !== name)) } : {}}
        compose={node ? undefined : can ? { on: (names, code) => setCompose(device.name, [...compose, ...names], code), off: (name) => setCompose(device.name, compose.filter((one) => one !== name)) } : {}} />
      {!can && (
        <div className="grid gap-1 text-sm text-ink-2">
          <p>This dashboard changes nothing. A project is added with a code from your authenticator app:</p>
          <Command text={`mulebox remote projects --device ${device.name} --add <project>`} />
        </div>
      )}
    </>
  );
}

export function Devices({ body, now, can }: { body: RemoteBody; now: number; can: boolean }) {
  const devices = sortDevices(body.devices ?? []).trusted, nodes = sortDevices(body.nodes ?? []).trusted as FarNode[];
  if (!devices.length && !nodes.length) {
    return <Empty title="No device is trusted now." hint="Pair a dev machine at home: `mulebox remote pair`." />;
  }
  const here = connected(body);
  const items: DeviceItem[] = [
    ...devices.map((device) => ({
      id: `dev-${device.name}`, icon: Laptop, name: device.name, pane: () => <Pane device={device} body={body} now={now} can={can} />,
      lines: [here.includes(device.name) ? "Away now, through the relay" : `Last used ${ago(device.last_used, now)}`, mayWords(device)] })),
    ...nodes.map((device) => ({
      id: `node-${device.name}`, icon: Server, name: device.name, pane: () => <Pane device={device} body={body} now={now} can={can} node />,
      lines: [`Node in another place, ${device.online ? "connected" : "offline"}`, mayWords(device, true)] })),
  ];
  return <DeviceList items={items} foot={<p className="text-sm text-ink-2"><WithCode text="Paired at home: a dev machine with `mulebox remote pair`, a node with `mulebox remote add-node`." /></p>} />;
}
