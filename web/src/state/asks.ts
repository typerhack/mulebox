// Agents' requests on this page: what waits comes with the live stream (the machines panel's
// `asks` and `allowed`); the settings history and the Agents option are read from `/api/asks`
// while a view needs them. An answer given here stays among the notices as a decided line, with
// Undo, until the node has taken the value (its history row has `in_force_at`); a decline
// until Got it. "Got it" on a grey tell is remembered in this browser.

import { useEffect } from "react";

import { problemText } from "../lib/api";
import { groupAsks, readAsks, sendAgents, sendAnswer, sendUndo, type AgentsOption, type Ask, type AskGroup, type AsksBody, type Change } from "../lib/asks";
import { decidedLine, type Line } from "../lib/asksText";
import { createStore, useStore } from "../lib/store";
import { watched } from "../lib/watched";
import { useMachines } from "./live";
import { dropKeyed, say } from "./notices";

export interface Decided { change: string; node: string; approve: boolean; line: Line; asks: string[] }
interface State { body: AsksBody | null; problem: string | null }

export const asksStore = createStore<State>({ body: null, problem: null });
export const decidedStore = createStore<Decided[]>([]);
export const undoneStore = createStore<Set<string>>(new Set());
// The review window, open on the groups the owner chose, wherever it was opened from, so it
// stays open when the last request is answered in it.
export const reviewStore = createStore<{ groups: AskGroup[]; opener: HTMLElement | null } | null>(null);

const GOT_IT = "mulebox.asks.got-it";
function readGotIt(): Set<string> {
  try { return new Set(JSON.parse(localStorage.getItem(GOT_IT) ?? "[]") as string[]); } catch { return new Set(); }
}
export const gotItStore = createStore<Set<string>>(readGotIt());
export function gotIt(id: string) {
  gotItStore.set((had) => new Set([...had, id]));
  try { localStorage.setItem(GOT_IT, JSON.stringify([...gotItStore.get()].slice(-200))); } catch { /* private mode: until the page closes */ }
}

// A history row the node has taken, or that is gone from the history: its decided line goes.
function settle(body: AsksBody) {
  decidedStore.set((had) => {
    const left = had.filter((d) => {
      const row = body.changes.find((c) => c.id === d.change);
      const undone = body.changes.some((c) => c.undo_of === d.change);
      return !d.approve || (!undone && (!row || row.in_force_at === null));
    });
    return left.length === had.length ? had : left;
  });
}
function took(body: AsksBody) {
  asksStore.set({ body, problem: null });
  settle(body);
}

export async function refreshAsks(): Promise<void> {
  try { took(await readAsks()); } catch (failure) { asksStore.set((had) => ({ ...had, problem: problemText(failure) })); }
}

// Told as it changes (lib/watched.ts) while a view shows the history, or a decided line waits.
const EVERY_MS = 5000;
let watchers = 0, stop: (() => void) | undefined;
function needed() {
  const on = watchers > 0 || decidedStore.get().some((d) => d.approve);
  if (on) stop ??= watched(() => ["/api/asks?history=50"], refreshAsks, EVERY_MS);
  else { stop?.(); stop = undefined; }
}
function watch(): () => void {
  watchers += 1;
  needed();
  return () => { watchers -= 1; needed(); };
}
export function startAsks(): () => void {
  const leave = decidedStore.subscribe(needed);
  return () => { leave(); stop?.(); stop = undefined; };
}
export function useAsksBody(): State {
  useEffect(() => watch(), []);
  return useStore(asksStore);
}

// Requests still waiting: the stream's, less those answered here since it was sent.
export function useWaiting(): AskGroup[] {
  const asks = useMachines()?.asks ?? [];
  const decided = useStore(decidedStore);
  const answered = new Set(decided.flatMap((d) => d.asks));
  return groupAsks(asks.filter((ask: Ask) => !answered.has(ask.id)));
}
export function useAllowed(): Change[] {
  const allowed = useMachines()?.allowed ?? [];
  const seen = useStore(gotItStore);
  return allowed.filter((change) => !seen.has(change.id));
}

// An answered request leaves the list, and the next one moves up under the pointer: for a
// moment no request takes an answer, so a double press never answers two.
export const SETTLE_MS = 1500;
export const settlingStore = createStore(false);
function pause() {
  settlingStore.set(true);
  setTimeout(() => settlingStore.set(false), SETTLE_MS);
}

// The answers on their way, by the requests they answer. Kept here and not in a row, as a row
// goes when the panel closes: one reopened while its answer travels stays off, and nothing is
// sent twice.
export const groupKey = (group: Pick<AskGroup, "node" | "setting">) => `${group.node}/${group.setting}`;
export const answeringStore = createStore<ReadonlySet<string>>(new Set());
const answering = (key: string, on: boolean) => answeringStore.set((had) => {
  const next = new Set(had);
  if (on) next.add(key); else next.delete(key);
  return next;
});

// Answer a node's requests; null when taken, else what went wrong in words. An answer is for the
// requests the owner saw: once one of them is answered, or while an answer for them travels,
// nothing is sent, so a late press never answers a request that came after.
export async function answer(group: AskGroup, approve: boolean, limit: string | null,
                             more: { value?: string; note?: string } = {}): Promise<string | null> {
  const key = groupKey(group), answered = new Set(decidedStore.get().flatMap((d) => d.asks));
  if (answeringStore.get().has(key)) return "An answer for it is on its way.";
  if (group.asks.some((ask) => answered.has(ask.id))) return "It was answered already.";
  answering(key, true);
  try {
    const body = await sendAnswer(group.node, approve, { ...more, setting: group.setting });
    const chosen = approve ? more.value ?? group.largest : null;
    const line = decidedLine(group, approve, chosen, limit), change = body.change_id ?? "";
    decidedStore.set((had) => [...had, { change, node: group.node, approve, asks: group.asks.map((a) => a.id), line }]);
    took(body);
    pause();
    // The line itself is under "Done lately"; its toast goes when the answer is undone there.
    say({ ...line, key: change ? saidKey(change) : undefined, undo: approve && change ? () => undo(change) : undefined });
    return null;
  } catch (failure) {
    return problemText(failure);
  } finally {
    answering(key, false);
  }
}
const saidKey = (change: string) => `change:${change}`;

export async function undo(change: string): Promise<string | null> {
  try {
    const body = await sendUndo(change);
    decidedStore.set((had) => had.filter((d) => d.change !== change));
    undoneStore.set((had) => new Set([...had, change]));
    dropKeyed(saidKey(change));
    took(body);
    return null;
  } catch (failure) {
    return problemText(failure);
  }
}
export const dropDecided = (change: string) => decidedStore.set((had) => had.filter((d) => d.change !== change));

export async function saveAgents(option: AgentsOption): Promise<string | null> {
  try { took(await sendAgents(option)); return null; } catch (failure) { return problemText(failure); }
}
