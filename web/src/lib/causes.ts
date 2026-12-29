// Why a page has nothing to show, and what to do about it (M36.7; docs/design.md, When something is
// wrong), for the screen that then stands in its place (features/screens/). Only what is known is said: by
// this server (`/healthz`), by the error code of a way through the relay (docs/errors.md), by the VPS where it
// was asked. Where that leaves two reasons, both are named.

import type { Away } from "./away";
import type { Conn, Health } from "../state/live";

export interface Cause {
  scene: "unavailable" | "broken" | "off" | "updating";
  code?: string | number;
  title: string;
  say: string[];
  command?: string;
  relay?: string;    // the words of a link to the relay's switch, on a dev machine's own page (features/away/RelaySwitch.tsx)
}

const RETRIES = "This page tries again by itself.";
// The gateway's own words for its lock (crates/mulebox-gateway/src/serve/state.rs): the same code also comes with
// the relay's 404, which says less (mulebox-link's call.rs).
export const LOCK_SHUT = "away mode is off on the node";

const updating = (node: string): Cause => ({
  scene: "updating", title: "Updating",
  say: [`${node} installs an update. This usually takes a minute or two.`, "This page comes back by itself."],
});

function fromAway(health: Health, node: string): Cause {
  const code = health.problem_code ?? undefined, at = { scene: "unavailable", code } as const;
  if (health.standing === "updating") return updating(node);
  if (health.relay === "off") {
    return { ...at, title: "The relay is off", relay: "Start the relay",
             say: [`${node} cannot be reached from away until it runs. Jobs there go on.`, "This machine can start it, with no code."] };
  }
  switch (code) {
    case "remote.away_off":
      if (health.problem?.includes(LOCK_SHUT)) {
        return { ...at, title: "Away mode is off", command: "mulebox away on",
                 say: [`${node} lets no machine in from away. Jobs there go on.`, "It can only be turned on at home, on a dev machine:"] };
      }
      if (health.relay !== "on" && health.vps) {
        return { ...at, title: `${node} cannot be reached`, relay: "Look at the relay",
                 say: [`The relay has no way to ${node}: away mode is off, or the relay is stopped.`, `${RETRIES} This machine can start the relay; away mode is turned on at home.`] };
      }
      return { ...at, title: `${node} cannot be reached`, command: "mulebox away on",
               say: [health.relay === "on" ? `The relay runs, but ${node} is not connected to it: away mode is off, or ${node} is off or has no internet.`
                       : `The relay has no way to ${node}: away mode is off, or the relay is stopped.`,
                     `${RETRIES} At home, this turns away mode on, and the relay with it:`] };
    case "relay.unreachable":
      if (health.relay === "on") {
        return { ...at, title: "The relay cannot be reached from here", say: ["It runs, but this network does not lead to it. Try another network.", RETRIES] };
      }
      return { ...at, title: "The relay does not answer", command: "mulebox relay status",
               say: [`Check that this machine is online. ${RETRIES}`, "On the VPS, this says whether the relay runs:"] };
    case "relay.refused":
      return { ...at, title: "The relay refused the connection", command: "mulebox relay status",
               say: [RETRIES, "If it stays, this says on the VPS which homes are connected:"] };
    case "remote.entry_down":
      return { ...at, title: `mulebox does not answer on ${node}`, command: "mulebox status",
               say: [`${node} is reached, but its queue is not running: mulebox was turned off there, or it restarts.`, `${RETRIES} On ${node}, this says which:`] };
    case "remote.not_paired": case "remote.revoked": case "remote.trust_expired":
      return { ...at, command: "mulebox remote pair",
               title: code === "remote.revoked" ? "This machine was revoked" : code === "remote.trust_expired" ? "This machine's trust has run out" : "This machine is not paired",
               say: [`${node} no longer lets it in from away.`, "At home, this pairs it again:"] };
    case "remote.gateway_old":
      return { ...at, code: undefined, title: `${node} has an older mulebox`, command: "mulebox remote upgrade",
               say: ["It cannot show its dashboard from away yet.", "From here, this upgrades it:"] };
    default:
      return { ...at, title: `${node} cannot be reached`, say: [...(health.problem ? [`What came back: ${health.problem}.`] : []), RETRIES] };
  }
}

// `shown`: whether the page has a queue, then nothing covers it. Null too while there is only a wait.
export function causeOf(conn: Conn, health: Health, shown: boolean, at: Away | null): Cause | null {
  if (shown || conn.state !== "lost") return null;
  if (conn.gone) {
    return at ? { scene: "unavailable", title: "This page has closed", say: ["The part of mulebox on this machine that served it has ended.", "Open the dashboard again from the mulebox icon, or with:"], command: "mulebox dashboard open" }
      : { scene: "unavailable", title: "The dashboard does not answer", command: "mulebox service restart dashboard",
          say: [`Jobs go on without it. ${RETRIES}`, "If it stays, on the machine that serves it:"] };
  }
  if (at) return health.problem ? fromAway(health, at.node) : null;
  if (health.standing === "updating") return updating("This node");
  if (health.standing === "off") {
    return { scene: "off", title: "mulebox is turned off", say: ["Its owner turned it off on this node. There, this turns it on again:"], command: "mulebox on" };
  }
  if (conn.gone === undefined) return null;  // not asked yet
  return { scene: "broken", title: "The queue cannot be read", command: "mulebox status",
           say: [`The dashboard answers, but the queue does not come. ${RETRIES}`, "If it stays, on the node with the queue:"] };
}
