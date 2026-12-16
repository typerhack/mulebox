// Where Storage opens (the user's pick, M33.3): what waits for the owner's word, the next
// folders to go on their own, and one line per part of the page with its size and what stands
// out in it, each leading to its tab. Nothing here is measured again: it is the node's report.

import { ChevronRight, Folder, History, Layers, Package, Workflow, Wrench, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { ago, bytes, plural } from "../../lib/format";
import { branchOf, fateText, goingNext, parts, retiredHere, type Report, type StorageBody, type Sweep } from "../../lib/storage";
import { storageQuestions } from "../../lib/storageQuestions";
import { storageHref, type StorageTab } from "../../lib/storageTabs";
import { useAsksBody } from "../../state/asks";
import { dockerSize, dockerUnused } from "./OtherRows";
import { StorageQuestion } from "./StorageQuestion";

const NEXT = 3;  // folders shown of what goes next; the window has them all

export const GOING_NEXT_ID = "storage-going-next";  // its heading takes the focus when what opened the full list is gone

// The heading the header's Storage count leads to (Header.tsx, goToQuestions).
export const DECIDE_ID = "storage-decide";

function Block({ title, id, side, children }: { title: string; id?: string; side?: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid min-w-0 gap-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h3 id={id} tabIndex={id ? -1 : undefined} className="text-sm font-semibold">{title}</h3>{side}
      </div>
      {children}
    </section>
  );
}

interface Line { tab: StorageTab; icon: LucideIcon; name: string; size: number | null; says: string }

function lines(body: StorageBody, report: Report, sweeps: Sweep[], changes: number | null, now: number): Line[] {
  const size = Object.fromEntries(parts(report).map((part) => [part.key, part.size]));
  const shown = report.projects.filter((p) => (p.folders.length || p.home) && !retiredHere(body, p.project));
  const folders = shown.reduce((a, p) => a + p.folders.length, 0);
  const due = goingNext(report, body).filter((f) => f.fate === "remove").length;
  const goes = !due ? "" : report.policy.auto_clean === false ? `; ${plural(due, "folder")} would go, with the cleanup on`
    : `; ${plural(due, "folder")} ${due === 1 ? "goes" : "go"} at the next cleanup`;
  const cached = report.projects.filter((p) => p.caches > 0).length;
  const docker = dockerSize(report), unused = dockerUnused(report);
  return [
    { tab: "projects", icon: Folder, name: "Projects", size: size.folders,
      says: shown.length ? `${plural(shown.length, "project")}, ${plural(folders, "branch folder")}${goes}` : "No project has run a job on this node yet" },
    { tab: "caches", icon: Package, name: "Package caches", size: size.caches,
      says: cached ? `${plural(cached, "project")}; kept, a job's packages come from them`
        : size.caches > 0 ? "Kept: caches no one project owns" : "None on this node" },
    { tab: "caches", icon: Wrench, name: "Toolchains and browsers", size: size.tools, says: "Kept: installed once, shared by every job" },
    { tab: "caches", icon: Workflow, name: "Runners and jobs", size: size.runners + size.other,
      says: "GitHub runners, uploads and the folders of running jobs" },
    { tab: "docker", icon: Layers, name: "Docker", size: docker,
      says: docker === null ? "Docker did not answer on this node, or is not installed"
        : `All of Docker on this node, not only mulebox's${unused ? `; ${bytes(unused)} unused, by Docker's count` : ""}` },
    { tab: "history", icon: History, name: "History", size: null,
      says: [sweeps.length ? `${plural(sweeps.length, "cleanup")}, the last ${ago(sweeps[0].started, now)}` : "No cleanup recorded yet",
             changes === null ? null : changes ? plural(changes, "settings change") : "no settings change"].filter(Boolean).join("; ") },
  ];
}

// `report` null: the node in view sent none. The questions of every node are still asked, and
// the history is a tab away.
interface Props { body: StorageBody; node: string | null; report: Report | null; sweeps: Sweep[]; now: number; onShowNext: (from: HTMLElement) => void }

export function Overview({ body, node, report, sweeps, now, onShowNext }: Props) {
  const questions = storageQuestions(body, node);
  const next = report ? goingNext(report, body) : [];
  const changes = useAsksBody().body?.changes?.length ?? null;
  return (
    <div className="grid min-w-0 gap-5">
      {questions.length > 0 && (
        <Block title={`To decide, ${questions.length}`} id={DECIDE_ID}>
          {questions.map((question) => <StorageQuestion key={question.project} question={question} body={body} />)}
        </Block>
      )}
      {!report && !questions.length && <p className="text-sm text-ink-2">Nothing waits for your word.</p>}
      {report && (
        <Block title="Going next" id={GOING_NEXT_ID} side={next.length > NEXT && (
          <button type="button" aria-haspopup="dialog" onClick={(event) => onShowNext(event.currentTarget)}
            className="text-sm font-medium underline touch:min-h-ctl-touch">
            Show all {next.length}
          </button>
        )}>
          {next.length ? (
            <ul className="next-list text-sm">
              {next.slice(0, NEXT).map((folder) => (
                <li key={`${folder.project}/${folder.folder}`}>
                  <code className="min-w-0 font-mono wrap-anywhere">{branchOf(body, folder.project, folder.folder) ?? folder.folder}</code>
                  <span className="min-w-0 text-ink-2 wrap-anywhere">{folder.project}</span>
                  <strong className="num text-right font-semibold">{bytes(folder.size)}</strong>
                  <span className={folder.fate === "remove" ? "font-medium" : "text-ink-2"}>{fateText(folder, report.policy)}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-ink-2">Nothing is due to go on its own on this node.</p>}
        </Block>
      )}
      {report && (
        <Block title={`What mulebox holds on ${node}`}>
          <nav aria-label="Parts, by size" className="part-list">
            {lines(body, report, sweeps, changes, now).map(({ tab, icon: Icon, name, size, says }) => (
              <a key={name} href={storageHref(tab)}>
                <Icon aria-hidden className="size-icon-s flex-none text-ink-2" />
                <strong className="min-w-0 font-semibold">{name}</strong>
                <span className="num text-right font-semibold">{size === null ? "" : bytes(size)}</span>
                <span className="says min-w-0 text-sm text-ink-2">{says}</span>
                <ChevronRight aria-hidden className="size-icon-s flex-none text-ink-2" />
              </a>
            ))}
          </nav>
        </Block>
      )}
    </div>
  );
}
