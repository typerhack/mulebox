// One Save for the Settings window: each category with an unsaved edit is sent to its own
// request (the order rules, each node's settings, GitHub CI's switches, Docker mirrors, the Agents option, retiring), all
// at once; a category that fails keeps its edits and its dot and says why, the others save.
// This browser's choices are not here: they apply at once.

import { isDirty } from "../lib/order";
import { unsaved as orderUnsaved } from "../lib/orderCategories";
import { NODE_PART } from "../lib/mirrors";
import { WHERE_PART } from "../lib/placement";
import { KEYS_OF, listed, placeName, type Cat } from "../lib/settingsCats";
import { changes } from "../lib/nodeSettings";
import { createStore, until, useStore } from "../lib/store";
import { agentsChange, agentsPickStore, discardAgents, saveAgentsPick } from "./agentsEdit";
import { asksStore } from "./asks";
import { discardFresh, freshChanges, freshStore, saveFresh } from "./freshEdits";
import { discardGate, gateChanges, gateStore, saveGate } from "./gateEdits";
import { discardLight, lightChanged, lightStore, saveLight } from "./lightEdits";
import { machinesStore } from "./live";
import { discardMirrors, mirrorChanges, mirrorsStore, saveMirrors } from "./mirrorEdits";
import { discardNodes, nodeEditsStore, saveNode } from "./nodeEdits";
import { discardRules, orderStore, saveRules } from "./order";
import { CODE_ASKED, discardPlacement, placementChanges, placementStore, savePlacement } from "./placementEdits";
import { discardRetire, retireChange, retireDraftStore, retiredStore, saveRetire } from "./retired";

// What failed, by where: "order", "ci", "mirrors", "agents", "retiring", "where" (jobs go), or "node:<name>" (its Nodes and Storage both).
export interface SaveState { saving: boolean; failed: Record<string, string>; said: string | null }
export const EMPTY_SAVE: SaveState = { saving: false, failed: {}, said: null };
export const saveStore = createStore<SaveState>(EMPTY_SAVE);

// Each Save is a run; Discard and closing start a new one, so a Save still on its way when the
// window was closed never writes its answer over a later Save's.
let run = 0;
export function forgetSave(): void {
  run += 1;
  saveStore.set(EMPTY_SAVE);
}

// Every place holding an unsaved edit: "order:<part>", "nodes:<node>", "nodes:*where", "storage:<node>", "mirrors:<list>", "ci", "light", "data", "agents", "retiring".
export function unsavedPlaces(): Set<string> {
  const found = new Set<string>();
  const { body, draft } = orderStore.get();
  if (body && draft) orderUnsaved(body.rules, draft).forEach((part) => found.add(`order:${part}`));
  for (const [name, edit] of Object.entries(nodeEditsStore.get())) {
    if (!edit.view) continue;
    const keys = Object.keys(changes(edit.view, edit.draft));
    for (const cat of ["nodes", "storage"] as const) {
      if (keys.some((key) => (KEYS_OF[cat] as readonly string[]).includes(key))) found.add(`${cat}:${name}`);
    }
  }
  if (Object.keys(gateChanges()).length) found.add("ci");
  if (lightChanged()) found.add("light");
  if (freshChanges().length) found.add("data");
  mirrorChanges().forEach((part) => found.add(`mirrors:${part}`));
  if (placementChanges().length) found.add(`nodes:${WHERE_PART}`);
  if (agentsChange()) found.add("agents");
  if (retireChange()) found.add("retiring");
  return found;
}

// The same, read again whenever any of the stores it reads changes.
export function useUnsaved(): Set<string> {
  useStore(orderStore); useStore(nodeEditsStore); useStore(gateStore); useStore(lightStore); useStore(freshStore); useStore(machinesStore); useStore(mirrorsStore); useStore(placementStore); useStore(agentsPickStore); useStore(asksStore);
  useStore(retireDraftStore); useStore(retiredStore);
  return unsavedPlaces();
}

// How the foot names them: "Order, Storage of build-1 and GitHub CI".
export function unsavedWords(places: Set<string>): string {
  const words: string[] = [];
  for (const place of places) {
    const [cat, part] = place.split(":") as [Cat, string | undefined];
    const name = cat === "order" ? "Order" : placeName(cat, cat === "mirrors" && part === NODE_PART ? "every node" : part);
    if (!words.includes(name)) words.push(name);
  }
  return listed(words);
}

export async function saveAll(): Promise<void> {
  if (saveStore.get().saving) return;
  const places = unsavedPlaces();
  const jobs: [string, string, () => Promise<string | null>][] = [];
  const { body, draft } = orderStore.get();
  if (body && draft && isDirty(body.rules, draft)) {
    jobs.push(["order", "Order", async () => {
      await until(orderStore, (state) => state.busy !== "saving");  // a reset or save on its way first
      const now = orderStore.get();
      if (!now.body || !now.draft || !isDirty(now.body.rules, now.draft)) return null;
      await saveRules();
      return orderStore.get().problem;
    }]);
  }
  const where = `nodes:${WHERE_PART}`;
  const nodes = new Set([...places].filter((p) => p !== where).filter((p) => p.startsWith("nodes:") || p.startsWith("storage:")).map((p) => p.split(":")[1]));
  for (const name of nodes) jobs.push([`node:${name}`, name, () => saveNode(name)]);
  if (places.has("ci")) jobs.push(["ci", "GitHub CI", saveGate]);
  if (places.has("light")) jobs.push(["light", "Light jobs", saveLight]);
  if (places.has("data")) jobs.push(["data", "Fresh data", saveFresh]);
  if ([...places].some((p) => p.startsWith("mirrors:"))) jobs.push(["mirrors", "Docker mirrors", saveMirrors]);
  if (places.has(where)) jobs.push(["where", "Where jobs go", () => savePlacement()]);
  if (places.has("agents")) jobs.push(["agents", "Agents", saveAgentsPick]);
  if (places.has("retiring")) jobs.push(["retiring", "Retiring", saveRetire]);
  if (!jobs.length) return;
  const mine = ++run;
  saveStore.set({ saving: true, failed: {}, said: null });
  const answers = await Promise.all(jobs.map(([, , run]) => run().catch((failure) => String(failure))));
  const failed: Record<string, string> = {};
  answers.forEach((problem, index) => { if (problem) failed[jobs[index][0]] = problem; });
  const saved = jobs.filter((_, index) => !answers[index]).map(([, name]) => name);
  const said = !saved.length ? null
    : jobs.length === 1 && jobs[0][0] === "order" ? orderStore.get().said
    : nodes.size && saved.some((name) => nodes.has(name)) ? `Saved: ${listed(saved)}. A node takes its change on its next check-in.`
    : `Saved: ${listed(saved)}.`;
  if (mine === run) saveStore.set({ saving: false, failed, said });
}

// "Save with the code", in the pane: the foot then says how it went, as after its own Save.
export async function saveWithCode(code: string): Promise<void> {
  const mine = ++run;
  const problem = await savePlacement(code);
  if (mine !== run) return;
  saveStore.set((state) => {
    const failed = { ...state.failed };
    delete failed.where;
    if (placementStore.get().needs) failed.where = CODE_ASKED;  // the code's own answer stands beside it
    else if (problem) failed.where = problem;
    return { saving: false, failed, said: problem ? null : "Saved: Where jobs go." };
  });
}

export function discardAll(): void {
  discardRules();
  discardNodes();
  discardGate();
  discardLight();
  discardFresh();
  discardMirrors();
  discardPlacement();
  discardAgents();
  discardRetire();
  forgetSave();
}

export const useSave = () => useStore(saveStore);
