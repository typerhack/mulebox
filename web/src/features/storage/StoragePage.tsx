// The Storage page: for the node the top row shows, its disk as one ruler whose legend is also
// the index, its automatic cleanup (what it does, what the last one did, Run now), then the
// page's parts as tabs (the user's pick, M33.3; lib/storageTabs.ts): the Overview, where the page
// opens, with what waits for a word first; Projects and their branch folders; Caches and tools;
// Docker's totals; History, the node's cleanups and every node's settings changes; Retired, the
// projects retired now and the rule that retires one by itself (M33.4). A retired project is
// left out of the lists, never out of the totals.
// The numbers are the node's last report, an hour old at most; the page measures nothing.

import { Folder, HardDrive, Lock } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { problemText } from "../../lib/api";
import { ago, bytes, plural } from "../../lib/format";
import { useStore } from "../../lib/store";
import { useHash, go } from "../../lib/router";
import { cleanable, held, measuredAt, sendKeep, suggestions } from "../../lib/storage";
import { storageQuestions } from "../../lib/storageQuestions";
import { PART_TAB, STORAGE_TABS, STORAGE_TAB_NAMES, storageHref, storageTab } from "../../lib/storageTabs";
import { tickStore, useMachines } from "../../state/live";
import { hostOf, pick, pickStore } from "../../state/picked";
import { removeFolders, setKeeps, useStorage } from "../../state/storage";
import { useRetired } from "../../state/retired";
import { current as retiredNow } from "../../lib/retired";
import { RetiredTab } from "../retired/RetiredTab";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { Panel } from "../../ui/Panel";
import { Segmented } from "../../ui/Segmented";
import { Tabs } from "../../ui/Tabs";
import { SettingsHistory } from "../asks/SettingsHistory";
import { CleanupHistory } from "./CleanupHistory";
import { CleanupLine } from "./CleanupLine";
import { DiskRuler } from "./DiskRuler";
import { GoingNextWindow } from "./GoingNext";
import { DockerRows, Head, OtherRows } from "./OtherRows";
import { GOING_NEXT_ID, Overview } from "./Overview";
import { ProjectRows, type Asking, type Controls } from "./ProjectRows";

const DAYS = 14;  // the days a cleanup's reason names when the node in view sent no report to say its own

export function StoragePage() {
  const { body, problem: unread } = useStorage();
  const retired = useRetired().body;
  const panel = useMachines();
  const picked = useStore(pickStore);
  const tab = storageTab(useHash());
  useStore(tickStore);
  const now = Date.now() / 1000;
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [asking, setAsking] = useState<Asking | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [showNext, setShowNext] = useState(false);
  const nextOpener = useRef<HTMLElement | null>(null);  // whichever button opened the list gets the focus back
  const showNextFrom = (from: HTMLElement) => { nextOpener.current = from; setShowNext(true); };
  // A link that led to another tab (an Overview line) is gone with its tab: the focus goes to
  // the tab now shown, not back to the top of the document.
  // The list of what goes next, closed: the focus is back on what opened it (ui/Window.tsx), or,
  // when that button left with a keep made in the list, on the list's heading.
  const shownNext = useRef(showNext);
  useEffect(() => {
    if (shownNext.current && !showNext && !nextOpener.current?.isConnected) document.getElementById(GOING_NEXT_ID)?.focus();
    shownNext.current = showNext;
  }, [showNext]);
  const lastTab = useRef(tab);
  useEffect(() => {
    if (lastTab.current === tab) return;
    lastTab.current = tab;
    const at = document.activeElement;
    if (!at || at === document.body) document.getElementById(`tab-${tab}`)?.focus();
  }, [tab]);

  if (!body) {
    return (
      <Panel strong title="Storage" label="Storage" icon={<HardDrive aria-hidden className="size-icon" />}>
        <p className="text-ink-2">{unread ? `The storage report could not be read. ${unread}` : "Reading what the nodes hold"}</p>
      </Panel>
    );
  }
  const name = body.nodes.find((n) => n.node === picked)?.node ?? body.nodes.find((n) => n.node === hostOf(panel)?.name)?.node
    ?? body.nodes[0]?.node ?? null;
  const node = body.nodes.find((n) => n.node === name) ?? null;
  const report = node?.report ?? null;

  const keep = (project: string, branch: string | null, on: boolean) => {
    setSaid(null);
    sendKeep(project, branch, on).then((reply) => setKeeps(reply.keeps),
      (failure) => setSaid(`Not ${on ? "kept" : "changed"}. ${problemText(failure)}`));
  };
  const remove = async () => {
    if (!asking || busy) return;
    setBusy(true);
    setProblem(null);
    // One folder, the whole project (an idle one's "Clean it"), or each folder that would go anyway.
    const project = report?.projects.find((p) => p.project === asking.project);
    const targets: (string | null)[] = asking.folder !== null ? [asking.folder] : asking.reset ? [null]
      : project ? cleanable(body, project).goes.map((f) => f.folder) : [];
    const failed = await removeFolders(body, asking.project, targets);
    if (failed) setProblem(failed);
    else {
      setAsking(null);
      setSaid("Removed. The sizes follow with each node's next cleanup, within the hour.");
    }
    setBusy(false);
  };
  const ctl: Controls = {
    editable: body.editable, open, asking, busy, problem, keep, remove,
    toggle: (project) => setOpen((had) => { const next = new Set(had); if (!next.delete(project)) next.add(project); return next; }),
    ask: (next) => { setProblem(null); setSaid(null); setAsking(next); },
  };
  const unreported = !node ? "" : node.online
    ? `${name} has sent no report yet. A node sends one after each sweep, the first a minute after it starts; a node on a mulebox older than 1.24 sends none: upgrade it with \`mulebox setup ${name}\`.`
    : `${name} is offline and never sent a report.`;
  const gone = body.retired ?? [];
  const shown = report?.projects.filter((p) => (p.folders.length || p.home) && !gone.includes(p.project)) ?? [];
  // A removal that failed on another node while its row left this one: said on top, as its list is gone.
  const asked = asking && shown.find((p) => p.project === asking.project);
  const orphan = Boolean(problem && asking && (!asked || (asking.folder !== null && !asked.folders.some((f) => f.folder === asking.folder))));
  const folders = shown.reduce((a, p) => a + p.folders.length, 0);
  const asks = suggestions(report, body).length;
  const sweeps = (body.history ?? []).filter((sweep) => sweep.node === name);
  // The count on Overview is the header's count on Storage: the questions its first block asks.
  const counts: Partial<Record<(typeof STORAGE_TABS)[number], number>> = {
    overview: storageQuestions(body, name).length || undefined, projects: shown.length || undefined,
    retired: retiredNow(retired).length || undefined,
  };

  return (
    <Panel strong title="Storage" label="Storage" icon={<HardDrive aria-hidden className="size-icon" />}
      head={body.nodes.length > 1 && (
        <Segmented small label="Node" value={name} choices={body.nodes.map((n) => ({ value: n.node, label: n.node }))}
          onChange={(next) => { setAsking(null); pick(next); }} />
      )}
      note={report ? `${name} holds ${bytes(held(report))}, measured ${ago(measuredAt(report), now)}` : undefined}
      bodyClassName="grid gap-3">
      {!body.editable && (
        <p className="flex items-start gap-3 rounded-m border border-line-strong bg-surface-2 px-3 py-2">
          <Lock aria-hidden className="status-icon mt-px size-icon flex-none text-queued" />
          <span><strong className="font-semibold">Read only: this dashboard's controls are off.</strong>{" "}
            <span className="text-ink-2"><WithCode text="Keep or clean from a dev machine: `mulebox project keep <project>`, `mulebox project reset <project>`." /></span></span>
        </p>
      )}
      {!node ? <p className="text-ink-2">No node has registered yet.</p> : !report ? <p className="text-ink-2"><WithCode text={unreported} /></p> : (
        <>
          <DiskRuler report={report} legend hrefOf={(part) => storageHref(PART_TAB[part])} />
          <CleanupLine node={node.node} online={node.online} report={report} editable={body.editable} now={now} body={body}
            machine={panel?.machines.find((m) => m.name === node.node) ?? null}>
            <Button aria-haspopup="dialog" onClick={(event) => showNextFrom(event.currentTarget)}>Show what goes next</Button>
          </CleanupLine>
        </>
      )}
      {said && <p role="status" className="text-sm font-medium">{said}</p>}
      {orphan && <p role="alert" className="text-sm font-semibold wrap-anywhere">Not all removed. {problem}</p>}
      {/* The tabs stand also with no report from this node: another node's question and the history are still to reach. */}
      <Tabs label="Parts of Storage" panelId="storage-part" value={tab}
        items={STORAGE_TABS.map((id) => ({ id, label: STORAGE_TAB_NAMES[id], count: counts[id] }))}
        onChange={(next) => { setAsking(null); go(storageHref(next)); }} />
      <div id="storage-part" role="tabpanel" aria-labelledby={`tab-${tab}`} className="grid min-w-0 gap-3 pt-1">
        {tab === "overview" && <Overview body={body} node={name} report={report} sweeps={sweeps} now={now} onShowNext={showNextFrom} />}
        {tab === "history" && (
          <>
            <CleanupHistory sweeps={sweeps} body={body} days={report?.policy.unused_days ?? DAYS} now={now} />
            <SettingsHistory now={now} />
          </>
        )}
        {tab === "retired" && <RetiredTab body={retired} now={now} />}
        {!report && tab !== "overview" && tab !== "history" && tab !== "retired" && (
          <p className="text-sm text-ink-2">{name ? `Nothing to list: ${name} has sent no report.` : "Nothing to list yet."}</p>
        )}
        {report && tab === "projects" && (
          <div className="keep-list keep-four">
            <Head icon={Folder} title="Projects" columns={["Size", "Last job", "What happens"]}
              note={`${plural(folders, "branch folder")}${asks ? `, ${plural(asks, "idle project")} to decide on` : ""}`} />
            <ProjectRows body={body} report={report} now={now} ctl={ctl} />
            {!shown.length && <p className="py-2 text-sm text-ink-2">No project has run a job on this node yet.</p>}
          </div>
        )}
        {report && tab === "caches" && <div className="keep-list"><OtherRows report={report} retired={gone} /></div>}
        {report && tab === "docker" && <div className="keep-list"><DockerRows report={report} /></div>}
      </div>
      {showNext && node && report && (
        <GoingNextWindow node={node.node} body={body} report={report} now={now} opener={nextOpener}
          onKeep={body.editable ? keep : undefined} onClose={() => setShowNext(false)} />
      )}
    </Panel>
  );
}
