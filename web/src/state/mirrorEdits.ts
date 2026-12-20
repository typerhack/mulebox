// Docker mirrors as the Settings window holds them (M16.17; the server: dashboard/mirrors_api.py):
// what the node said, and the viewer's lists until Save, by part (every node's under NODE_PART, a
// project's under its name). A change waits for the window's Save, like every other setting (the
// owner's decision, 2026-12-20); Save sends each changed list whole, the `set` of `mulebox mirrors
// set`, or takes a project's list away when it was emptied, then reads again. Each edit keeps the
// list it was made from (`base`), sent with it: when an agent or a terminal changed that list
// meanwhile the node refuses the Save, and the pane says so before it, so nothing is overwritten
// unseen. Edits are held while a Save is on its way and until the node's answer is read.

import { getJson, post, problemText } from "../lib/api";
import { NODE_PART, isMirrors, storedOwn, type MirrorsBody } from "../lib/mirrors";
import { createStore, until, useStore } from "../lib/store";

export interface MirrorEdit { list: string[]; base: string[] }
export interface MirrorsState {
  body: MirrorsBody | null;
  draft: Map<string, MirrorEdit>;
  added: Set<string>;            // projects given a list here, not saved yet
  problem: string | null;
  busy: boolean;
}

export const EMPTY_MIRRORS: MirrorsState = { body: null, draft: new Map(), added: new Set(), problem: null, busy: false };
export const mirrorsStore = createStore<MirrorsState>(EMPTY_MIRRORS);
const patch = (part: Partial<MirrorsState>) => mirrorsStore.set((state) => ({ ...state, ...part }));
let asked = 0;  // only the latest read is shown

const same = (a: string[], b: string[]) => a.length === b.length && a.every((s, i) => s === b[i]);

// A list as the node keeps it: a project with none has an empty one.
export const storedList = (body: MirrorsBody, part: string) => (part === NODE_PART ? body.node : storedOwn(body, part) ?? []);

// A list as the viewer sees it: their edit, else what is stored.
export function listOf(state: MirrorsState, part: string): string[] {
  return state.draft.get(part)?.list ?? (state.body ? storedList(state.body, part) : []);
}

// The parts whose edit still differs from what is stored.
export function mirrorChanges(state: MirrorsState = mirrorsStore.get()): string[] {
  const { body, draft } = state;
  if (!body) return [];
  return [...draft.keys()].filter((part) => !same(draft.get(part)!.list, storedList(body, part)));
}

// Whether the stored list changed since the viewer's edit of it began: Save would be refused.
export function changedMeanwhile(state: MirrorsState, part: string): boolean {
  const edit = state.draft.get(part);
  return Boolean(edit && state.body && !same(edit.base, storedList(state.body, part)));
}

// The projects listed under the category: those with a list stored, and those given one here.
export function listedProjects(state: MirrorsState): string[] {
  const stored = Object.keys(state.body?.projects ?? {});
  const added = [...state.added, ...state.draft.keys()].filter((part) => part !== NODE_PART && !stored.includes(part));
  return [...stored, ...[...new Set(added)].sort()];
}

// Edits that match what is stored now are no edits.
function pruned(body: MirrorsBody, draft: Map<string, MirrorEdit>): Map<string, MirrorEdit> {
  return new Map([...draft].filter(([part, edit]) => !same(edit.list, storedList(body, part))));
}

export async function loadMirrors(): Promise<void> {
  const mine = ++asked;
  try {
    const body = await getJson<unknown>("/api/mirrors");
    if (mine !== asked) return;
    if (!isMirrors(body)) { patch({ problem: "Could not read the mirrors." }); return; }
    mirrorsStore.set((state) => ({ ...state, body, problem: null, draft: pruned(body, state.draft) }));
  } catch (failure) {
    if (mine === asked) patch({ problem: `Could not read the mirrors. ${problemText(failure)}` });
  }
}

export function editList(part: string, list: string[]): void {
  mirrorsStore.set((state) => {
    if (state.busy || !state.body) return state;
    const stored = storedList(state.body, part);
    const base = state.draft.get(part)?.base ?? stored;
    const draft = new Map(state.draft);
    if (same(list, stored) || same(list, base)) draft.delete(part);  // back as it was: no edit
    else draft.set(part, { list, base });
    return { ...state, draft };
  });
}

// A project given a list here starts with none of its own, so its jobs still use every node's.
export const startList = (project: string) =>
  mirrorsStore.set((state) => (state.added.has(project) || (state.body && storedOwn(state.body, project))
    ? state : { ...state, added: new Set([...state.added, project]) }));

// The viewer's edit of one list goes, so the list shows as it is now.
export const dropEdit = (part: string) => mirrorsStore.set((state) => {
  const draft = new Map(state.draft);
  draft.delete(part);
  return { ...state, draft };
});

export const discardMirrors = () => patch({ draft: new Map(), added: new Set() });

// Sends every changed list; gives back why one failed, or null. A list sent is forgotten, one
// that failed and those after it stay unsaved. A save already on its way is waited for first;
// edits stay held until the node's answer is read, so none starts from the list before it.
export async function saveMirrors(): Promise<string | null> {
  await until(mirrorsStore, (state) => !state.busy);
  const left = mirrorChanges();
  if (!left.length) return null;
  patch({ busy: true, problem: null });
  let problem: string | null = null;
  for (const part of left) {
    const edit = mirrorsStore.get().draft.get(part)!;
    try {
      await post("/api/mirrors", { project: part === NODE_PART ? "" : part, sources: edit.list.length ? edit.list : null, base: edit.base });
      mirrorsStore.set((state) => {
        const draft = new Map(state.draft), added = new Set(state.added);
        draft.delete(part);
        added.delete(part);
        return { ...state, draft, added };
      });
    } catch (failure) {
      problem = `Not saved. ${problemText(failure)}`;
      break;
    }
  }
  await loadMirrors();
  patch({ busy: false, problem });
  return problem;
}

export const useMirrors = () => useStore(mirrorsStore);
