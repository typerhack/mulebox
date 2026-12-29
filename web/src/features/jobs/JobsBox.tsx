// The Jobs box: tabs with live counts, remembered per browser, each showing one thing. Queue
// is what is happening now, by machine; Failed and Passed are the results that are one or the
// other, GitHub jobs included; Recent is the last finished jobs the queue keeps (a cancelled
// job is neither a pass nor a failure, so only Recent and History list it). The first time the
// node starts in a day, those are today's alone (`fresh_since`, docs/design.md, A fresh start each day).
// A job that ends while the box is open marks the tab that lists it until that tab is opened
// (TabMark.tsx, M33.15), and its card holds a moment in its lane (EndedCard.tsx).

import { Radio, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { FAILED, clockSeconds, stateOf } from "../../lib/format";
import { away } from "../../lib/away";
import type { Job, QueueSnapshot } from "../../lib/types";
import { useStore } from "../../lib/store";
import { marksStore, seenTab, watchEnded } from "../../state/ended";
import { connStore, useHeard, useMachines, useQueue } from "../../state/live";
import { WithCode } from "../../ui/Code";
import { Empty, Panel } from "../../ui/Panel";
import { Tabs, type TabItem } from "../../ui/Tabs";
import { GateButton } from "../gate/GateButton";
import { OrderButton } from "../order/OrderButton";
import { DoneList } from "./DoneList";
import { Lanes } from "./Lanes";
import { TabMark } from "./TabMark";
import { UpgradeEnd } from "./UpgradeEnd";

type TabId = "queue" | "failed" | "passed" | "recent";
const TABS: { id: TabId; label: string; pick: (s: QueueSnapshot) => Job[] }[] = [
  { id: "queue", label: "Queue", pick: (s) => [...s.running, ...s.queued] },
  { id: "failed", label: "Failed", pick: (s) => s.recent.filter((j) => FAILED.has(stateOf(j))) },
  { id: "passed", label: "Passed", pick: (s) => s.recent.filter((j) => stateOf(j) === "passed") },
  { id: "recent", label: "Recent", pick: (s) => s.recent },
];
// The page opens on the queue (the owner, 2026-12-26: opened on yesterday's Failed tab it was empty, and
// looked dead with six jobs in line). The tab chosen since is kept while the page is open, for the way back from a job.
let chosen: TabId = "queue";
const PANEL_ID = "jobs-panel";

const KEPT = 20; // the most finished jobs the queue sends (dashboard/data.py, QUEUE_FINISHED)

function scopeOf(tab: TabId, count: number, kept: number, today: boolean): string {
  if (today) {
    if (!kept) return "Nothing has finished today yet.";
    return tab === "recent" ? kept >= KEPT ? `The last ${kept} jobs finished today.` : "The jobs finished today."
      : count ? `${count} of the jobs finished today.` : "None of the jobs finished today.";
  }
  return tab === "recent" ? `The last ${kept} finished jobs.`
    : count ? `${count} of the last ${kept} finished jobs.` : `None of the last ${kept} finished jobs.`;
}

function Finished({ tab, jobs, kept, today }: { tab: TabId; jobs: Job[]; kept: number; today: boolean }) {
  const scope = scopeOf(tab, jobs.length, kept, today);
  return (
    <>
      {jobs.length > 0 && <DoneList jobs={jobs} last="machine" />}
      <p className="pt-3 text-sm text-ink-2">{scope} <a href="#/history">History</a> has them all.</p>
    </>
  );
}

// While the page cannot hear the coordinator, the box keeps what it last heard and says so
// (M32.5): never emptied by a restart or a reload after an upgrade (lib/carry.ts).
// A dev machine's own page whose server has ended does not come back by itself, so it says how to open it.
function Unheard({ at }: { at: number }) {
  const closed = useStore(connStore, (conn) => Boolean(conn.gone)) && away() !== null;
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm font-medium text-ink-1">
      <Radio aria-hidden className="status-icon size-icon text-warning" />
      <span>Not connected. Showing what the page last heard, at <span className="num">{clockSeconds(at)}</span>.{closed && <WithCode text=" This page has closed: `mulebox dashboard open` opens it again." />}</span>
    </span>
  );
}

export function JobsBox() {
  const snapshot = useQueue(), machines = useMachines(), heard = useHeard();
  const [tab, setTab] = useState<TabId>(chosen);
  const open = useRef(tab);
  useEffect(() => watchEnded(() => open.current), []);
  useEffect(() => { open.current = tab; seenTab(tab); }, [tab]);
  const marks = useStore(marksStore);
  const choose = (id: TabId) => { chosen = id; setTab(id); };
  const current = TABS.find((item) => item.id === tab) ?? TABS[0];
  const asked = snapshot ? TABS[0].pick(snapshot).filter((job) => job.question).length : 0;
  const items: TabItem<TabId>[] = TABS.map((item) => ({
    id: item.id, label: item.label, count: snapshot ? item.pick(snapshot).length : null,
    extra: item.id === "queue" && asked ? (
      <span title={`${asked} waiting for an answer`} className="inline-flex items-center gap-1 text-xs">
        <TriangleAlert aria-hidden className="status-icon size-icon-s text-warning" />
        <span className="sr-only">{asked} waiting for an answer</span>
      </span>
    ) : item.id !== "queue" ? <TabMark marks={marks[item.id]} /> : null,
  }));
  return (
    <Panel title="Jobs" label="Jobs" strong head={snapshot && heard !== null ? <Unheard at={heard} /> : null}>
      {/* The order of the line and smart CI (M34.7) are settings for the node, so their buttons
          keep one place: the tab row's end, while the queue is shown. Each opens the one Settings
          window at its own category (features/settings/). */}
      <Tabs items={items} value={tab} onChange={choose} label="Job views" panelId={PANEL_ID} className="mb-3"
        end={tab === "queue" && snapshot && !away() ? <span className="flex flex-wrap gap-2"><GateButton /><OrderButton /></span> : null} />
      {snapshot && <UpgradeEnd snapshot={snapshot} />}
      <div role="tabpanel" id={PANEL_ID} aria-labelledby={`tab-${tab}`} tabIndex={-1} className="focus:outline-none">
        {!snapshot ? <Empty title="Loading the queue" hint="It shows as soon as the dashboard answers. If this stays, a browser extension may be blocking the page's scripts; `mulebox queue` shows the same in a terminal." />
          : tab === "queue" ? <Lanes snapshot={snapshot} machines={machines} />
            : <Finished tab={tab} jobs={current.pick(snapshot)} kept={snapshot.recent.length}
                today={snapshot.fresh_since != null} />}
      </div>
    </Panel>
  );
}
