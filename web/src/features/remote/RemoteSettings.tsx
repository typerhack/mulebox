// The Settings tab of the Remote access page (M27.10, part 1: read only): the limits for each
// device, away mode's rules and device trust, each with the command that changes it on the node
// (coordinator/gateway_admin.py, `mulebox remote-gateway limits`; `mulebox away` on a dev machine).
// Raising a limit asks a code from the authenticator app; lowering asks none.

import { KeyRound, SlidersHorizontal, Timer } from "lucide-react";
import type { ReactNode } from "react";

import { bytes } from "../../lib/format";
import type { Limits, RemoteBody } from "../../lib/remote";
import { Command } from "./Command";

const Line = ({ name, children }: { name: string; children: ReactNode }) => (
  <p className="rs-line"><span className="text-ink-2">{name}</span><span className="num font-medium">{children}</span></p>
);

function Card({ icon, title, says, children, how }: { icon: ReactNode; title: string; says: string; children: ReactNode; how: ReactNode }) {
  return (
    <section className="rs-card" aria-label={title}>
      <h3 className="flex items-center gap-2 font-semibold">{icon}{title}</h3>
      <p className="text-sm text-ink-2">{says}</p>
      <div className="grid gap-2">{children}</div>
      <div className="grid gap-1 text-sm text-ink-2">{how}</div>
    </section>
  );
}

export function RemoteSettings({ body }: { body: RemoteBody }) {
  const limits: Limits | null = body.limits ?? null;
  return (
    <div className="rs-grid">
      <Card icon={<SlidersHorizontal aria-hidden className="size-icon" />} title="Limits, for each device"
        says="What one device may hold at once from away."
        how={<>
          <p>Changed on the node; a higher number asks a code, a lower one none:</p>
          <Command text="mulebox remote-gateway limits --uploads 2" />
          <p>Also <code className="font-mono whitespace-nowrap">--sessions</code>, <code className="font-mono whitespace-nowrap">--upload-bytes</code>, <code className="font-mono whitespace-nowrap">--queued-jobs</code> and <code className="font-mono whitespace-nowrap">--watches</code>.</p>
        </>}>
        {limits ? <>
          <Line name="Sessions">{limits.sessions}</Line>
          <Line name="Uploads at once">{limits.uploads}</Line>
          <Line name="Size of one upload">{bytes(limits.upload_bytes)}</Line>
          <Line name="Jobs waiting in line">{limits.queued_jobs}</Line>
          <Line name="Logs followed">{limits.watches}</Line>
        </> : <p className="text-sm">The gateway did not say its limits.</p>}
      </Card>
      <Card icon={<Timer aria-hidden className="size-icon" />} title="Away mode" says="How long the way in stays open. It always ends by itself."
        how={<>
          <p>Turned on from a dev machine at home, with a code; off from anywhere, with none:</p>
          <Command text="mulebox away on --for 12h" />
        </>}>
        <Line name="When no length is given">12 hours</Line>
        <Line name="At most">7 days</Line>
      </Card>
      <Card icon={<KeyRound aria-hidden className="size-icon" />} title="Device trust" says="After either, the device is paired again at home."
        how={<p>Fixed by the gateway.</p>}>
        <Line name="Ends when unused for">30 days</Line>
        <Line name="Ends in all after">90 days</Line>
        <Line name="Codes from the authenticator app">{body.two_factor === "set" ? "Set" : body.two_factor === "waiting" ? "Waiting for the first code" : "Not set"}</Line>
      </Card>
    </div>
  );
}
