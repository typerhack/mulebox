// The Remote access page (M27.10, page B of docs/design-system/remote-access-mockup.html, the
// owner's pick): the route on top as a lines board (RouteBoard, M27.11) with
// Active now under it, then tabs for Devices, Device history, Settings, Audit log and Settings history. Opened
// from the header's route mark, shown while away mode is on. With no gateway on the node it says
// how to set remote access up; a gateway that refused is said in its words.

import { Globe } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { noteOf, sortDevices } from "../../lib/remote";
import { useStore } from "../../lib/store";
import { tickStore, useMachines } from "../../state/live";
import { useRemote } from "../../state/remote";
import { WithCode } from "../../ui/Code";
import { Panel } from "../../ui/Panel";
import { Tabs } from "../../ui/Tabs";
import { ActiveNow } from "./ActiveNow";
import { AuditLog } from "./AuditLog";
import { DeviceHistory } from "./DeviceHistory";
import { Devices } from "./Devices";
import { RemoteHistory } from "./RemoteHistory";
import { RemoteSettings } from "./RemoteSettings";
import { RouteBoard } from "./RouteBoard";

type Tab = "devices" | "former" | "settings" | "audit" | "changes";
const ICON = <Globe aria-hidden className="size-icon" />;

function Plain({ title, lines }: { title: string; lines: string[] }) {
  return (
    <Panel title="Remote access" label="Remote access" icon={ICON} strong>
      <div className="grid max-w-read gap-2">
        <p className="font-semibold">{title}</p>
        {lines.map((line) => <p key={line} className="text-sm text-ink-2"><WithCode text={line} /></p>)}
      </div>
    </Panel>
  );
}

export function RemotePage() {
  const { body, problem } = useRemote();
  const machines = useMachines()?.machines ?? [];
  const can = Boolean(useStore(tokenStore));
  const [tab, setTab] = useState<Tab>("devices");
  useStore(tickStore);
  const now = Date.now() / 1000;
  if (!body) return <Plain title={problem ? "The dashboard could not read remote access." : "Reading remote access."} lines={problem ? [problem] : []} />;
  if (!body.installed) {
    return <Plain title="Remote access is not set up on this node." lines={[
      "It lets a paired dev machine use mulebox away from home, through a relay on a VPS you have. Nothing is open until you turn away mode on.",
      "From a dev machine at home, `mulebox remote setup` does every step it can and gives the rest as one sudo line; then it pairs the machine with a code from your authenticator app.",
      "docs/install.md, Pairing a dev machine for remote access, says each step.",
    ]} />;
  }
  if (body.error) {
    return <Plain title="The gateway did not answer the dashboard." lines={[body.error, "Away mode and devices are still in force as the gateway last set them; `mulebox away status` on a dev machine says them."]} />;
  }
  const node = machines.find((m) => m.host)?.name ?? machines[0]?.name ?? "The node";
  const trusted = sortDevices(body.devices ?? []).trusted.length + sortDevices(body.nodes ?? []).trusted.length;
  return (
    <>
      <Panel title="Remote access" label="Remote access" icon={ICON} strong note={noteOf(body, now)}>
        <div className="grid gap-4">
          <RouteBoard body={body} node={node} machines={machines} now={now} can={can} />
          <ActiveNow body={body} now={now} />
        </div>
      </Panel>
      <section aria-label="Devices and settings" className="min-w-0 rounded-l border border-line bg-surface-1">
        <Tabs<Tab> label="Remote access" value={tab} onChange={setTab} panelId="remote-tab" className="px-3"
          items={[{ id: "devices", label: "Devices", count: trusted }, { id: "former", label: "Device history" }, { id: "settings", label: "Settings" }, { id: "audit", label: "Audit log" }, { id: "changes", label: "Settings history" }]} />
        <div id="remote-tab" role="tabpanel" aria-labelledby={`tab-${tab}`} className="p-3">
          {tab === "devices" ? <Devices body={body} now={now} can={can} />
            : tab === "former" ? <DeviceHistory body={body} now={now} />
            : tab === "settings" ? <RemoteSettings body={body} can={can} />
            : tab === "audit" ? <AuditLog now={now} />
            : <RemoteHistory now={now} />}
        </div>
      </section>
    </>
  );
}
