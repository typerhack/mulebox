// The Settings tab of the Remote access page (M27.10): the limits for each device, changed here
// (LimitsCard: raising asks a code from the authenticator app, lowering none), then away mode's
// rules and device trust, read only with the command that changes them (`mulebox away` on a dev
// machine: turning it on also switches the relay on the VPS, which the node cannot reach).

import { KeyRound, Timer } from "lucide-react";
import type { ReactNode } from "react";

import { canTurnOn } from "../../lib/relayRow";
import type { RemoteBody } from "../../lib/remote";
import { Command } from "./Command";
import { LimitsCard } from "./LimitsCard";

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

export function RemoteSettings({ body, can }: { body: RemoteBody; can: boolean }) {
  return (
    <div className="rs-grid">
      <LimitsCard limits={body.limits ?? null} can={can} />
      {canTurnOn(body) ? (
        <Card icon={<Timer aria-hidden className="size-icon" />} title="How long it stays on" says="Turned on with the relay's switch above, with your code, or from a dev machine at home. Off from either, with none."
          how={<><p>From a dev machine, which starts the relay on its VPS too:</p><Command text="mulebox away on --always" /></>}>
          <Line name="For a time">5 minutes to 7 days</Line>
          <Line name="Or">until you turn it off</Line>
        </Card>
      ) : <Card icon={<Timer aria-hidden className="size-icon" />} title="Away mode" says="How long the way in stays open. It always ends by itself."
        how={<>
          <p>Turned on from a dev machine at home, with a code; off from anywhere, with none:</p>
          <Command text="mulebox away on --for 12h" />
          <p>It stays a command: it also switches on the relay on the VPS, which the node cannot reach.</p>
        </>}>
        <Line name="When no length is given">12 hours</Line>
        <Line name="At most">7 days</Line>
      </Card>}
      <Card icon={<KeyRound aria-hidden className="size-icon" />} title="Device trust" says="After either, the device is paired again at home."
        how={<p>Fixed by the gateway.</p>}>
        <Line name="Ends when unused for">30 days</Line>
        <Line name="Ends in all after">90 days</Line>
        <Line name="Codes from the authenticator app">{body.two_factor === "set" ? "Set" : body.two_factor === "waiting" ? "Waiting for the first code" : "Not set"}</Line>
      </Card>
    </div>
  );
}
