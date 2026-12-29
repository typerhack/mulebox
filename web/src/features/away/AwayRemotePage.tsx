// The Remote access page opened away from home (M36, design.md, The Remote access page, from away): this dev
// machine's own way in, and what it may do, in the same shape as at home (features/remote/). The
// gateway on the node says what may be changed from here (`may`); what may not is one line, never a
// dead control.

import { Ban, Globe, Lock, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";

import type { Away } from "../../lib/away";
import { LEFT_AT_HOME, lockedWords, wayWords } from "../../lib/remoteAway";
import { useStore } from "../../lib/store";
import { connStore, tickStore } from "../../state/live";
import { relayStore } from "../../state/relaySwitch";
import { changeAway, readRemoteAway, remoteAwayStore, useRemoteAway } from "../../state/remoteAway";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { Panel } from "../../ui/Panel";
import { Tabs } from "../../ui/Tabs";
import { AuditRow } from "../remote/AuditLog";
import { CodeAsk } from "../remote/CodeAsk";
import { LimitLines } from "../remote/LimitsCard";
import { AwayDevices } from "./AwayDevices";
import { RelaySwitch } from "./RelaySwitch";

type Tab = "devices" | "limits" | "audit";
const ICON = <Globe aria-hidden className="size-icon" />;
const ENDED = {
  lock: "The lock is shut, and this dev machine is cut off with every other one. Open it again at home, with `mulebox away on`.",
  revoke_self: "This dev machine is revoked and cut off. Pair it again at home, with `mulebox remote pair`.",
};

export function AwayRemotePage({ at }: { at: Away }) {
  const { body, problem, ended } = useRemoteAway();
  const [tab, setTab] = useState<Tab>("devices"), [shutting, setShutting] = useState(false);
  useStore(tickStore);
  const now = Date.now() / 1000;
  const lost = useStore(connStore).state === "lost", home = useStore(relayStore).body?.home;
  useEffect(() => { if (!lost && remoteAwayStore.get().problem) void readRemoteAway(); }, [lost]);  // the node is back
  const relay = <RelaySwitch at={at} now={now} />;
  if (home) return <>{relay}<p className="max-w-read text-sm text-ink-2"><WithCode text={`You are at home. The devices, limits and audit log are on ${at.node}'s own dashboard: \`mulebox dashboard open\`.`} /></p></>;
  if (lost && !ended) return relay;  // it says why the node is silent; what was read before is old, and nothing of it can be changed now
  if (ended || !body) {
    return (
      <>{relay}<Panel title="Remote access" label="Remote access" icon={ICON} strong>
        <div className="grid max-w-read justify-items-start gap-2">
          <p className="font-semibold">{ended ? (ended === "lock" ? "The lock is shut" : "This dev machine is revoked") : problem ? `${at.node} did not say its remote access` : "Reading remote access."}</p>
          {(ended || problem) && <p className="text-sm text-ink-2"><WithCode text={ended ? ENDED[ended] : problem!} /></p>}
          {!ended && problem && <Button onClick={() => void readRemoteAway()}>Try again</Button>}
        </div>
      </Panel></>
    );
  }
  const names = Object.fromEntries(body.relays.length > 1 ? body.relays.map((one) => [one.id!, one.name!]) : []), both = body.relays.length > 1;
  const locked = lockedWords(body, now);
  return (
    <>
      {relay}
      <Panel title="Remote access" label="Remote access" icon={ICON} strong>
        <div className="grid gap-3">
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
            <div className="grid max-w-read gap-1 text-sm text-ink-2">{wayWords(body, at.node).map((line) => <p key={line}>{line}</p>)}</div>
            {body.may.includes("lock") && !shutting && <Button tone="danger" onClick={() => setShutting(true)}><Lock aria-hidden className="size-icon-s" />Shut the lock</Button>}
          </div>
          {shutting && (
            <CodeAsk danger title="Shut the lock?" keep="Keep it open" onKeep={() => setShutting(false)} go={() => changeAway("lock")}
              means={`${both ? `At ${body.relays.map((one) => one.name).join(" and ")}, the relays this machine uses. ` : ""}Every dev machine ${both ? "that comes by them" : "away"} is cut off at once, this one too. Only home opens it again.`}
              action={<><Lock aria-hidden className="size-icon-s" />Shut it now</>} />
          )}
          {locked && <p role="status" className="flex max-w-read items-start gap-2 text-sm"><Ban aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />{locked}</p>}
          {problem && <p role="alert" className="flex items-start gap-2 text-sm"><TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" /><span>Not read again, so this may be old: <WithCode text={problem} /></span></p>}
        </div>
      </Panel>
      <section aria-label="Devices and limits" className="min-w-0 rounded-l border border-line bg-surface-1">
        <Tabs<Tab> label="Remote access" value={tab} onChange={setTab} panelId="remote-tab" className="px-3"
          items={[{ id: "devices", label: "Devices", count: 1 + body.others.length }, { id: "limits", label: "Limits" }, { id: "audit", label: "Audit log" }]} />
        <div id="remote-tab" role="tabpanel" aria-labelledby={`tab-${tab}`} className="p-3">
          {tab === "devices" ? <AwayDevices body={body} now={now} />
            : tab === "limits" ? (
              <div className="grid max-w-read gap-2">
                <p className="text-sm text-ink-2">What one dev machine may hold at once from away.</p><LimitLines limits={body.limits} />
              </div>
            ) : (
              <section aria-label="Audit log" className="grid gap-1">
                <p className="text-sm text-ink-2">What this dev machine did, newest first, its last 100 lines at most.</p>
                <ul className="rl">{body.audit.map((entry, index) => <AuditRow key={`${entry.at}-${entry.event}-${index}`} entry={entry} now={now} relays={names} />)}</ul>
              </section>
            )}
        </div>
      </section>
      <p className="max-w-read text-sm text-ink-2">{LEFT_AT_HOME}</p>
    </>
  );
}
