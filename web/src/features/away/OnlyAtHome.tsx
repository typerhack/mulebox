// A page that is there only at home, reached from away by a link or an old address.

import type { Away } from "../../lib/away";
import { Empty, Panel } from "../../ui/Panel";

export function OnlyAtHome({ at, name }: { at: Away; name: string }) {
  return (
    <Panel title={name} label={name} strong>
      <Empty title={`${name} opens only at home`}
        hint={`Away from home this page shows ${at.node}'s queue, machines and history. Open the dashboard again on your home network for the rest.`} />
    </Panel>
  );
}
