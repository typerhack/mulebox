// The node's relays, a row each with a switch (M36.2, M36.4; option B of docs/design-system/m36/relay-on.html,
// the owner's pick; RelayRow). With one relay it is that row alone; with several each has its own name, time and
// switch, and who uses which opens under them. An older gateway cannot be turned on from here: RemotePage leaves
// this out; one that knows a single relay is given another in its place.

import { Globe, Plus } from "lucide-react";
import { useState } from "react";

import { canAdd, MOST_RELAYS, relaysOf } from "../../lib/relays";
import type { RemoteBody } from "../../lib/remote";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { RelayRow } from "./RelayRow";
import { TurnOn } from "./TurnOn";
import { WhoUses } from "./WhoUses";

export function RelayPanel({ body, node, now, can }: { body: RemoteBody; node: string; now: number; can: boolean }) {
  const [open, setOpen] = useState<"add" | "uses" | null>(null);
  const relays = relaysOf(body), none = !relays.length, many = relays.length > 1, more = canAdd(body);
  const adds = can && open !== "add" && (none || (more && relays.length < MOST_RELAYS));
  return (
    <Panel title="Remote access" label="Remote access" icon={<Globe aria-hidden className="size-icon" />} strong
      head={adds ? <Button onClick={() => setOpen("add")}><Plus aria-hidden className="size-icon-s" />Add a relay</Button> : undefined}>
      <div className="grid gap-3">
        {none && open !== "add" && <p className="max-w-read text-sm text-ink-2">No relay is set for this node yet. A relay is a small program on a VPS you have: it lets a dev machine you paired
          reach {node} away from home, and can read nothing that passes.</p>}
        {!none && <div className="rly-list">{relays.map((relay) => (
          <RelayRow key={relay.id ?? "one"} body={body} relay={relay} node={node} now={now} can={can} alone={!many} busy={open !== null} onUses={many ? () => setOpen("uses") : undefined} />))}</div>}
        {open === "add" && (
          <div className="rly-in">
            <TurnOn host={null} node={node} now={now} first="always" adding beside={more} sealed={body.sealed} own={body.protected === false}
              onDone={(added) => setOpen(added && !none ? "uses" : null)} />
          </div>
        )}
        {open === "uses" && many && <WhoUses body={body} relays={body.relays ?? []} can={can} onClose={() => setOpen(null)} />}
        {!none && <p className="text-sm text-ink-2">{can ? "The switch closes the node's side at once, with no code. Turning it on asks your code." : "This dashboard's controls are off, so it is not switched from here."}
          {many && " No relay knows of another."}</p>}
      </div>
    </Panel>
  );
}
