// A page that is there only at home, reached from away by a link or an old address.

import type { Away } from "../../lib/away";
import { Empty, Panel } from "../../ui/Panel";

export function OnlyAtHome({ at, name }: { at: Away; name: string }) {
  return (
    <Panel title={name} label={name} strong>
      <Empty title={`${name} opens only at home`}
        hint={`This dashboard was opened from away and leaves the owner's settings out. On your home network, \`mulebox dashboard open\` opens ${at.node}'s own, with this page.`} />
    </Panel>
  );
}
