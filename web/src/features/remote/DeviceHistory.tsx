// The Device history tab of the Remote access page (the owner, 2026-12-29: the Devices tab is for
// the ones let in now): every pairing that was revoked or ran out, under its device's name, as a
// machine paired again leaves its earlier pairing here. A device still trusted says so, so its
// old rows are not read as its state now.

import { Laptop, Server, ShieldOff } from "lucide-react";

import { formerDevices, trustWords, type Former, type RemoteBody } from "../../lib/remote";
import { Empty } from "../../ui/Panel";

function One({ former, now, node }: { former: Former; now: number; node?: boolean }) {
  const Kind = node ? Server : Laptop;
  return (
    <li className="rl-row rl-change">
      <Kind aria-hidden className="mt-hair size-icon text-ink-2" />
      <div className="grid min-w-0 gap-1">
        <p className="truncate font-semibold">{former.name}</p>
        {former.trusted && <p className="text-sm text-ink-2">Trusted now with a newer pairing.</p>}
        <ul className="grid gap-1 text-sm text-ink-2">
          {former.rows.map((row) => (
            <li key={`${row.fingerprint}-${row.paired_at}`} className="flex items-start gap-2">
              <ShieldOff aria-hidden className="mt-hair size-icon-s flex-none" /><span className="min-w-0 break-words">{trustWords(row, now).text}</span>
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}

export function DeviceHistory({ body, now }: { body: RemoteBody; now: number }) {
  const devices = formerDevices(body.devices ?? []), nodes = formerDevices(body.nodes ?? []);
  if (!devices.length && !nodes.length) {
    return <Empty title="No device was let go yet." hint="A device you revoke, or one whose trust runs out, is listed here." />;
  }
  return (
    <section aria-label="Device history" className="grid gap-1">
      <p className="text-sm text-ink-2">Pairings that are refused now, newest first.</p>
      <ul className="rl">
        {devices.map((former) => <One key={former.name} former={former} now={now} />)}
        {nodes.map((former) => <One key={`node-${former.name}`} former={former} now={now} node />)}
      </ul>
    </section>
  );
}
