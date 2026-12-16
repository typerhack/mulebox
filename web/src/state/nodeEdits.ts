// Each node's settings as the Settings window holds them (Nodes and Storage): what the node
// reported (lib/nodeSettings.ts), the viewer's edits until Save, and why the last request
// failed. One store, so the window's list, its panes and its search show the same edits.
//
// Answers can come back in any order: every request of a node takes a turn (lib/turns.ts) and
// is shown only while it is that node's newest, so a read asked before a save never undoes it.
// Nothing of a node can be edited while its save is on its way; of the edits, only what was
// sent is forgotten, and the node is read again after it.

import { problemText } from "../lib/api";
import { changes, dropPending, readSettings, saveSettings, unsent, type Draft, type NodeSettings } from "../lib/nodeSettings";
import { createStore, until, useStore } from "../lib/store";
import { createTurns, type Turns } from "../lib/turns";

export interface NodeEdit {
  view: NodeSettings | null;
  draft: Draft;
  problem: { text: string; read?: boolean } | null;
  busy: boolean;
}

const BLANK: NodeEdit = { view: null, draft: {}, problem: null, busy: false };
export const nodeEditsStore = createStore<Record<string, NodeEdit>>({});
const turns = new Map<string, Turns>();
const reading = new Map<string, number>();
const turnsOf = (name: string) => { if (!turns.has(name)) turns.set(name, createTurns()); return turns.get(name) as Turns; };

export const nodeEdit = (name: string): NodeEdit => nodeEditsStore.get()[name] ?? BLANK;
const patch = (name: string, part: Partial<NodeEdit> | ((had: NodeEdit) => Partial<NodeEdit>)) =>
  nodeEditsStore.set((all) => {
    const had = all[name] ?? BLANK;
    return { ...all, [name]: { ...had, ...(typeof part === "function" ? part(had) : part) } };
  });

export const isReadingNode = (name: string) => Boolean(reading.get(name));

// Only the edits that still differ from what the node has: one put back, or one the node took
// meanwhile (from this viewer or another), is no edit, so a later Save never sends it over a
// change made since.
const pruned = (view: NodeSettings | null, draft: Draft): Draft => {
  if (!view) return draft;
  const left = changes(view, draft);
  return Object.keys(left).length === Object.keys(draft).length ? draft : left;
};

// Reads a node's settings. Edits are kept, apart from what was read, but for those it now has.
export function readNode(name: string): Promise<void> {
  if (nodeEdit(name).busy) return Promise.resolve();  // the save reads again when it is done
  const mine = turnsOf(name).take();
  reading.set(name, mine);
  return readSettings(name).then((view) => {
    if (turnsOf(name).newest(mine)) patch(name, (had) => ({ view, draft: pruned(view, had.draft), problem: had.problem?.read ? null : had.problem }));
  }, (failure) => {
    if (turnsOf(name).newest(mine)) patch(name, { problem: { text: `Not read. ${problemText(failure)}`, read: true } });
  }).finally(() => { if (reading.get(name) === mine) reading.delete(name); });
}

export const editNode = (name: string, change: Draft) =>
  patch(name, (had) => (had.busy ? {} : { draft: pruned(had.view, { ...had.draft, ...change }) }));

// What Save would send for a node: only what differs from what was last sent.
export const nodeChanges = (name: string): Draft => {
  const { view, draft } = nodeEdit(name);
  return view ? changes(view, draft) : {};
};

// A save or a drop: its answer is shown, then the node is read again, as that answer may be
// older than what the row has said since. Gives back why it failed, or null; one asked while
// another of the node is on its way is refused, never taken for done.
async function send(name: string, ask: () => Promise<NodeSettings>, failed: string, sent?: Draft): Promise<string | null> {
  if (nodeEdit(name).busy) return `${failed} A change to ${name} is still on its way.`;
  turnsOf(name).take();
  patch(name, { busy: true, problem: null });
  let problem: string | null = null;
  try {
    const view = await ask();
    turnsOf(name).take();
    patch(name, (had) => ({ view, draft: pruned(view, sent ? unsent(had.draft, sent) : had.draft) }));
  } catch (failure) {
    problem = `${failed} ${problemText(failure)}`;
    patch(name, { problem: { text: problem } });
  }
  patch(name, { busy: false });
  void readNode(name);
  return problem;
}

// Waits for a drop or save of the node already on its way, then sends what is still unsaved.
export async function saveNode(name: string): Promise<string | null> {
  await until(nodeEditsStore, (all) => !all[name]?.busy);
  const body = nodeChanges(name);
  if (!Object.keys(body).length) return null;
  return send(name, () => saveSettings(name, body), "Not saved.", body);
}

// One setting's pending change goes when the node is asked for what it already has; with no
// key, every pending change of the node goes.
export function dropNode(name: string, key?: keyof Draft): void {
  if (!key) { void send(name, () => dropPending(name), "Not dropped."); return; }
  const now = nodeEdit(name).view?.current?.[key];
  if (now !== undefined) void send(name, () => saveSettings(name, { [key]: now }), "Not dropped.");
}

export const discardNodes = () =>
  nodeEditsStore.set((all) => Object.fromEntries(Object.entries(all).map(([name, had]) => [name, { ...had, draft: {} }])));

export const useNodeEdit = (name: string) => useStore(nodeEditsStore, (all) => all[name] ?? BLANK);
export const useNodeEdits = () => useStore(nodeEditsStore);
