// The Settings history tab of the Remote access page (M27.10): every change to remote access the
// node keeps beside its other settings changes (`/api/asks`'s `changes`, setting `away`:
// coordinator/gateway_admin.py, `remember`), newest first. Revocations and limits come with the
// audit log (part 2).

import { History, House, Timer } from "lucide-react";

import { remoteChanges } from "../../lib/remote";
import { useAsksBody } from "../../state/asks";
import { Empty } from "../../ui/Panel";

export function RemoteHistory({ now }: { now: number }) {
  const { body, problem } = useAsksBody();
  if (!body) return <p className="py-2 text-sm text-ink-2">{problem ?? "Reading the settings history."}</p>;
  const rows = remoteChanges(body.changes, now);
  if (!rows.length) {
    return <Empty icon={<History aria-hidden className="size-icon" />} title="No change to remote access yet."
      hint="Remote access switched on or off is listed here, with who did it." />;
  }
  return (
    <section aria-label="Settings history" className="grid gap-1">
      <p className="text-sm text-ink-2">Every change to remote access, newest first.</p>
      <ul className="rl">
        {rows.map((row) => (
          <li key={row.id} className="rl-row rl-change">
            {row.on ? <Timer aria-hidden className="mt-hair size-icon text-ink-2" /> : <House aria-hidden className="mt-hair size-icon text-ink-2" />}
            <div className="grid gap-1">
              <p className="font-semibold">{row.title}</p>
              {row.by && <p className="text-sm text-ink-2">By {row.by}.</p>}
            </div>
            <time className="num text-sm whitespace-nowrap text-ink-2">{row.at}</time>
          </li>
        ))}
      </ul>
    </section>
  );
}
