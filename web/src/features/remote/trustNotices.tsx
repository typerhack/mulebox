// Pairings that end within two weeks, under To know at the node (M36.2): a dev machine is paired again
// at home alone, and with remote access always on nobody would think of it before it stops.

import { KeyRound } from "lucide-react";

import { day, plural } from "../../lib/format";
import type { RemoteRoute } from "../../lib/route";
import { LinkButton } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";

export function trustNotices(route: RemoteRoute | null, now: number): Notice[] {
  return (route?.trust_soon ?? []).filter((one) => one.ends > now).map(({ name, ends, unused }): Notice => {
    const left = Math.ceil((ends - now) / 86400);
    return {
      id: `trust:${name}:${day(ends, now)}`, group: "know", level: "warning", hideable: true, Icon: KeyRound,
      content: (
        <NoticeBody head={`${name}'s pairing ends in ${plural(left, "day")}, on ${day(ends, now)}.`}
          rest={unused ? "It was not used from away for a while. One use from away keeps it, or pair it again at home."
            : "A pairing lasts 90 days at most. Pair it again at home before then, or it is refused away from home."}>
          <LinkButton href="#/remote">Open Remote access</LinkButton>
        </NoticeBody>
      ),
    };
  });
}
