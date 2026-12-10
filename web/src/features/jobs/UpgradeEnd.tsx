// How the last upgrade ended, in one line at the top of the Jobs box (M32.5): the row has left the
// queue by then, so whichever tab is open says it. "Upgraded to X" only once the page itself read
// the node's version and health after the row ended (lib/upgradeEnd.ts); until then it says it is
// checking, and asks again every few seconds: `/healthz` and the machine list, as a node's heartbeat
// sends no event. Past three minutes it says plainly the node has not answered as X, and asks on.
// Dismissed per tab, and gone 15 minutes after.

import { CircleCheck, CircleX, LoaderCircle, TriangleAlert, Unplug, X, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { jobHref } from "../../lib/format";
import { useStore } from "../../lib/store";
import type { QueueSnapshot } from "../../lib/types";
import { answerOf, endingOf, lastEnded, type EndKind, type Ending } from "../../lib/upgradeEnd";
import { follow, followedJobs } from "../../state/followed";
import { checkHealth, checkMachines, healthStore, useAge, useMachines } from "../../state/live";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";

const CHECK_EVERY_MS = 5000;
const KEY = "mulebox-upgrade-dismissed";
// When this page first saw each row ended, by its own clock: the health read must come after.
const seenAt = new Map<string, number>();

function readDismissed(): Set<string> {
  try { return new Set(JSON.parse(sessionStorage.getItem(KEY) ?? "[]") as string[]); } catch { return new Set(); }
}

const LOOKS: Record<EndKind, { Icon: LucideIcon; tone: string; spins?: boolean }> = {
  upgraded: { Icon: CircleCheck, tone: "text-passed" },
  checking: { Icon: LoaderCircle, tone: "text-running", spins: true },
  unconfirmed: { Icon: TriangleAlert, tone: "text-warning" },
  differs: { Icon: TriangleAlert, tone: "text-warning" },
  failed: { Icon: CircleX, tone: "text-failed" },
  lost: { Icon: Unplug, tone: "text-failed" },
};

function words({ kind, node, target, answers }: Ending): [string, ReactNode] {
  const as = answers ? <>answers as <span className="num">{answers}</span></> : "has not answered yet";
  switch (kind) {
    case "upgraded": return [`Upgraded to ${target}.`, <>Checked after the upgrade: {node} {as} and is up.</>];
    case "checking": return [`Upgrading ${node} to ${target}.`, "Checking the version it answers with and its health."];
    case "unconfirmed": return [`The upgrade to ${target} passed, but ${node} has not answered as ${target} in 3 minutes.`,
      <>It {as}. Still checking.</>];
    case "differs": return [`The upgrade to ${target} passed, but ${node} does not answer as ${target}.`, <>It {as}.</>];
    case "failed": return [`Not upgraded to ${target}.`, <>{node} {as}.</>];
    case "lost": return [`Lost contact with the upgrade to ${target}.`,
      <>It was let go at its limit; {node} {answers ? as : "is known once it answers"}.</>];
  }
}

export function UpgradeEnd({ snapshot }: { snapshot: QueueSnapshot }) {
  const age = useAge(), machines = useMachines(), health = useStore(healthStore);
  const [dismissed, setDismissed] = useState(readDismissed);
  const job = lastEnded(snapshot.recent, (snapshot.now ?? Date.now() / 1000) + age, dismissed, followedJobs());
  if (job) {
    follow([job]);  // only the one it follows
    if (!seenAt.has(job.job_id)) seenAt.set(job.job_id, Date.now() / 1000);
  }
  const seen = job ? seenAt.get(job.job_id) ?? 0 : 0;
  const ending = job ? endingOf(job, answerOf(job, machines?.machines ?? null, health, seen), Date.now() / 1000 - seen) : null;
  const checking = ending?.kind === "checking", asking = checking || ending?.kind === "unconfirmed";
  useEffect(() => {
    if (!asking) return;
    const ask = () => { void checkHealth(); void checkMachines(); };
    ask();
    const timer = setInterval(ask, CHECK_EVERY_MS);
    return () => clearInterval(timer);
  }, [asking, job?.job_id]);
  if (!ending || !job) return null;
  const dismiss = () => {
    const next = new Set(dismissed).add(job.job_id);
    try { sessionStorage.setItem(KEY, JSON.stringify([...next])); } catch { /* kept for this page only */ }
    setDismissed(next);
  };
  const look = LOOKS[ending.kind];
  const [title, more] = words(ending);
  return (
    <div role="status" aria-label="How the last upgrade ended"
      className="mb-3 flex items-start gap-2 rounded-m border border-line bg-surface-2 px-3 py-2">
      <look.Icon aria-hidden className={cx("status-icon mt-hair size-icon flex-none", look.tone, look.spins && "animate-spin")} />
      <p className="min-w-0 flex-1 text-sm text-ink-1">
        <strong className="font-semibold">{title}</strong>{" "}
        <span className="text-ink-2">{more}</span>{" "}
        <a href={jobHref(job)} className="whitespace-nowrap">The upgrade's page</a>
      </p>
      {!checking && <IconButton label="Dismiss" small onClick={dismiss}><X aria-hidden className="size-icon" /></IconButton>}
    </div>
  );
}
