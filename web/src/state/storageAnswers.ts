// The answers to Storage's questions (lib/storageQuestions.ts) while they are on their way:
// which is being sent, what went wrong, and whether the list of what goes is open, per project.
// Kept here and not in the card, as a card is drawn in more than one place (the Storage page's
// Overview, the notification center) and leaves the page with its tab: a request still running
// is shown as running wherever the question is drawn again, and its failure is not lost.

import { problemText } from "../lib/api";
import { sendKeep } from "../lib/storage";
import { createStore, useStore } from "../lib/store";
import { removeFolders, setKeeps, storageStore } from "./storage";

export interface Answer { busy: "keep" | "clean" | null; problem: string | null; listing: boolean }
const NONE: Answer = { busy: null, problem: null, listing: false };
// A Map, as a project may be named like a property every object has (`constructor`).
export const answerStore = createStore<ReadonlyMap<string, Answer>>(new Map());
export const useAnswer = (project: string): Answer => useStore(answerStore).get(project) ?? NONE;

const put = (project: string, change: Partial<Answer>) =>
  answerStore.set((had) => new Map(had).set(project, { ...(had.get(project) ?? NONE), ...change }));
const busy = (project: string) => Boolean(answerStore.get().get(project)?.busy);

// Open or close the list of what Clean it removes; either way an older failure is put away.
export const listAnswer = (project: string, listing: boolean) => { if (!busy(project)) put(project, { listing, problem: null }); };

// Keep it: no rule removes the project, on any node, and the question stops.
export async function keepProject(project: string): Promise<void> {
  if (busy(project)) return;
  put(project, { busy: "keep", problem: null });
  try {
    setKeeps((await sendKeep(project, null, true)).keeps);
    put(project, { busy: null, listing: false });
  } catch (failure) {
    put(project, { busy: null, problem: `Not kept. ${problemText(failure)}` });
  }
}

// Clean it, confirmed: the whole project, on every node. A failure keeps the list open with it.
export async function cleanProject(project: string): Promise<void> {
  const body = storageStore.get().body;
  if (busy(project) || !body) return;
  put(project, { busy: "clean", problem: null, listing: true });
  const failed = await removeFolders(body, project, [null]);
  put(project, { busy: null, problem: failed, listing: failed !== null });
}
