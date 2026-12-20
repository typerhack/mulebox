// The internet among the notices (M33.16; docs/design-system/m33/internet.html, "The notice"):
// no online node reaching the internet stops work, as jobs that download fail; a node without
// it among others that have it, or one that reaches only some hosts, is to know. "Not known"
// has none of its own: an offline node already has one. When it is back the notice leaves, and
// a toast and a line under "Done lately" say so (state/internet.ts).

import { CloudAlert, CloudOff, RotateCw } from "lucide-react";

import { tokenStore } from "../../lib/api";
import { clockTime } from "../../lib/format";
import { andList, internetOf, netState, nodeSentence, outHosts, summarize, upHosts, purposeOf } from "../../lib/internet";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { netMarkRef, netOpenStore, openMirrors } from "../../state/internet";
import { openStore } from "../../state/notices";
import { Button } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { useNetCheck } from "./useNetCheck";

function showChecked() {
  openStore.set(false);   // one panel at a time: the internet's opens from its mark
  netOpenStore.set(true);
  netMarkRef.current?.focus();
}

function Actions({ nodes, mirrors }: { nodes: Machine[]; mirrors?: boolean }) {
  const token = useStore(tokenStore);
  const check = useNetCheck(nodes);
  return (
    <>
      {token && (
        <Button disabled={check.waiting} onClick={() => void check.ask()}>
          <RotateCw aria-hidden className="size-icon-s" />{check.waiting ? "Checking" : "Check now"}
        </Button>
      )}
      <Button tone="ghost" aria-haspopup="dialog" onClick={showChecked}>What was checked</Button>
      {mirrors && <Button tone="ghost" aria-haspopup="dialog" onClick={() => openMirrors("notices")}>Docker mirrors</Button>}
      {check.problem && <span role="alert" className="basis-full text-sm font-semibold">{check.problem}</span>}
    </>
  );
}

const hostNames = (m: Machine) => andList(internetOf(m)?.hosts.map((h) => h.host) ?? []);
const sentence = (text: string) => `${text}.`;

function partlyBody(m: Machine, fine: string[]) {
  const net = internetOf(m);
  if (!net || netState(m) === "out") {
    return { hub: false, head: sentence(nodeSentence(m)),
             rest: `${fine.length ? `${andList(fine)} reach${fine.length === 1 ? "es" : ""} it. ` : ""}Its jobs that download will fail there; it checks again every 30 s.` };
  }
  const out = outHosts(net), hub = out.some((h) => h.use === "docker-hub");
  const up = upHosts(net).map((h) => h.host);
  return { hub, head: `${m.name} cannot reach ${andList(out.map((h) => purposeOf(h).name))}${net.since ? ` since ${clockTime(net.since)}` : ""}.`,
           rest: `${up.length ? `${andList(up)} answer${up.length === 1 ? "s" : ""}. ` : ""}${hub
             ? "Jobs that pull images from Docker Hub may fail, unless a mirror serves them."
             : "Jobs that download from it may fail."}` };
}

export function internetNotices(machines: Machine[]): Notice[] {
  const summary = summarize(machines);
  if (summary.state === "out") {
    const nodes = summary.wrong, one = nodes.length === 1 ? nodes[0] : null;
    const head = one ? sentence(nodeSentence(one)) : `${summary.long.replace("No internet", "No node reaches the internet")}.`;
    return [{
      id: "internet:all", group: "stops", level: "danger", Icon: CloudOff,
      content: (
        <NoticeBody head={head}
          rest={`Tried ${one ? hostNames(one) : "the hosts jobs depend on"}; none answered. Jobs that download will fail; jobs that need nothing from outside still run. ${one ? `${one.name} checks` : "Each node checks"} again every 30 s.`}>
          <Actions nodes={nodes} />
        </NoticeBody>
      ),
    }];
  }
  if (summary.state !== "partly") return [];
  const known = summary.online.filter((m) => netState(m) !== "unknown");
  return summary.wrong.map((m): Notice => {
    const fine = known.filter((other) => netState(other) === "connected").map((other) => other.name);
    const { head, rest, hub } = partlyBody(m, fine);
    return {
      id: `internet:${m.name}`, group: "know", level: "warning", hideable: true, Icon: netState(m) === "out" ? CloudOff : CloudAlert,
      content: <NoticeBody head={head} rest={rest}><Actions nodes={[m]} mirrors={hub} /></NoticeBody>,
    };
  });
}
