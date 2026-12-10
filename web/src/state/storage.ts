// The storage reply, read once when the page opens and again every minute while it is in
// view: the Storage page, the Disk panel's line, the header's count and the low-space line all
// read this one copy. A report changes with a node's sweep, hourly, so a minute is often
// enough; a change made here reads it again at once.
//
// A removal shows before the node's next report says so: what the viewer removed is left out
// of the lists until a report newer than the removal comes.

import { problemText } from "../lib/api";
import { createStore, useStore } from "../lib/store";
import { branchOf, readStorage, type Keep, type Report, type StorageBody } from "../lib/storage";
import { sendRemove } from "../lib/storageOrders";

const EVERY_MS = 60_000;
interface State { body: StorageBody | null; problem: string | null }
export const storageStore = createStore<State>({ body: null, problem: null });
// `except`: nodes that hold it and were offline, so it is still there.
interface Gone { project: string; folder: string | null; at: number; except?: string[] }
export const goneStore = createStore<Gone[]>([]);

export async function refreshStorage(): Promise<void> {
  try {
    const body = await readStorage();
    storageStore.set({ body, problem: null });
  } catch (failure) {
    storageStore.set((had) => ({ ...had, problem: problemText(failure) }));
  }
}

export function startStorage(): () => void {
  void refreshStorage();
  const timer = setInterval(() => { if (!document.hidden) void refreshStorage(); }, EVERY_MS);
  return () => clearInterval(timer);
}

export const setKeeps = (keeps: Keep[]) =>
  storageStore.set((had) => (had.body ? { ...had, body: { ...had.body, keeps } } : had));
export const markGone = (project: string, folder: string | null, except: string[] = []) =>
  goneStore.set((had) => [...had, { project, folder, at: Date.now() / 1000, except }]);

const foldersOf = (body: StorageBody, node: string, project: string) =>
  body.nodes.find((n) => n.node === node)?.report?.projects.find((p) => p.project === project) ?? null;
// What an offline node, never asked, has of the project (`folder` null) or of that folder, by
// its last report: "holds" it; "none" of it, by a report newer than the last job known anywhere;
// or "maybe", with no report or one older than that job, as it may have run it since.
function heldOn(body: StorageBody, node: string, project: string, folder: string | null): "holds" | "maybe" | "none" {
  const found = foldersOf(body, node, project);
  if (found && (folder === null ? found.folders.length > 0 || found.home > 0 : found.folders.some((f) => f.folder === folder))) return "holds";
  const at = body.nodes.find((n) => n.node === node)?.report?.at;
  const used = Math.max(0, ...body.nodes.flatMap((n) => foldersOf(body, n.node, project)?.folders ?? [])
    .filter((f) => folder === null || f.folder === folder).map((f) => f.last_used ?? 0));
  return at !== undefined && at >= used ? "none" : "maybe";
}
const are = (nodes: string[]) => `${nodes.join(", ")} ${nodes.length === 1 ? "is" : "are"}`;

// Remove a project's branch folders, one request each, on every node that has them; `null` in
// the list is the whole project (`mulebox project reset --yes`). What went is left out of the
// lists at once, but not on an offline node that holds it or may: that node was never asked, so
// it is said and its lists stay. Resolves with what went wrong, in words, or null when every
// node that could hold it did it.
export async function removeFolders(body: StorageBody, project: string, folders: (string | null)[]): Promise<string | null> {
  const failed: string[] = [];
  for (const folder of folders) {
    try {
      const { problems, offline } = await sendRemove(project, folder === null ? null : branchOf(body, project, folder));
      const missed = offline.filter((node) => heldOn(body, node, project, folder) === "holds");
      const maybe = offline.filter((node) => heldOn(body, node, project, folder) === "maybe");
      if (problems.length) failed.push(...problems); else markGone(project, folder, [...missed, ...maybe]);
      if (missed.length) failed.push(`${are(missed)} offline, so nothing was removed there.`);
      if (maybe.length) failed.push(`${are(maybe)} offline and may still hold it: its last report is missing, or older than the last job.`);
      if (missed.length + maybe.length) failed.push(`Clean it again once ${missed.length + maybe.length === 1 ? "it is" : "they are"} back online.`);
    } catch (failure) {
      failed.push(problemText(failure));
    }
  }
  await refreshStorage();
  return failed.length ? [...new Set(failed)].join(" ") : null;
}

// A node's report without what the viewer removed since it was measured. A cleaned project
// keeps its package caches, as the node does.
export function without(report: Report, gone: Gone[], node?: string): Report {
  const fresh = gone.filter((g) => g.at > report.at && !(node !== undefined && g.except?.includes(node)));
  if (!fresh.length) return report;
  const whole = (project: string) => fresh.some((g) => g.project === project && g.folder === null);
  const went = (project: string, folder: string) =>
    fresh.some((g) => g.project === project && (g.folder === null || g.folder === folder));
  return {
    ...report,
    projects: report.projects.filter((p) => !whole(p.project) || p.caches > 0)
      .map((p) => (whole(p.project) ? { ...p, home: 0, folders: [] } : { ...p, folders: p.folders.filter((f) => !went(p.project, f.folder)) })),
    // A clean that a node never got leaves the project's question, so what is left to do is said there.
    idle: report.idle.filter((idle) => !fresh.some((g) => g.project === idle.project && g.folder === null && !g.except?.length)),
    short: report.short && { ...report.short, folders: report.short.folders.filter((f) => !went(f.project, f.folder)) },
  };
}

export function useStorage(): State & { body: StorageBody | null } {
  const state = useStore(storageStore), gone = useStore(goneStore);
  if (!state.body || !gone.length) return state;
  return { ...state, body: { ...state.body, nodes: state.body.nodes.map((node) =>
    (node.report ? { ...node, report: without(node.report, gone, node.node) } : node)) } };
}
