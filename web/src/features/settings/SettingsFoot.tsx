// The foot of the Settings window, one for every category: where the unsaved edits are, Save,
// which sends each category's edits to its own request (state/settingsSave.ts), and Discard.
// A category that failed says why here and keeps its dot. With Order open and nothing unsaved,
// "Reset to defaults" asks twice, as it drops every rule. A category where nothing waits for Save
// (AT_ONCE) shows no Save while nothing is unsaved elsewhere, and says "Saved" once a change was made
// (state/applied.ts). Closing with unsaved edits asks first.
// Where this page has no controls it names the commands instead.

import { Check } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { tokenStore } from "../../lib/api";
import { isDefault } from "../../lib/order";
import { AT_ONCE, placeName, type Cat, type Place } from "../../lib/settingsCats";
import { WHERE_NAME, WHERE_PART } from "../../lib/placement";
import { orderNote } from "../../lib/settingsWords";
import { useStore } from "../../lib/store";
import { appliedStore, forgetApplied } from "../../state/applied";
import { agentsPickStore } from "../../state/agentsEdit";
import { freshStore } from "../../state/freshEdits";
import { gateStore } from "../../state/gateEdits";
import { lightStore } from "../../state/lightEdits";
import { mirrorsStore } from "../../state/mirrorEdits";
import { nodeEditsStore } from "../../state/nodeEdits";
import { orderStore, resetRules } from "../../state/order";
import { placementStore } from "../../state/placementEdits";
import { discardAll, saveAll, unsavedWords, useSave } from "../../state/settingsSave";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";

const READ_ONLY = "This dashboard's controls are off, so settings can only be read here. Change them with `mulebox queue rules`, `mulebox machine config`, `mulebox nodes order`, `mulebox gate`, `mulebox light`, `mulebox mirrors` and `mulebox dashboard password`.";

// Where a failure happened, in the foot's words.
function failedName(key: string): string {
  if (key.startsWith("node:")) return key.slice(5);
  return key === "where" ? WHERE_NAME : placeName(key as Cat);
}

// Every edit held, as one string: a Reset asked for is taken back once any of them changes.
const editsNow = () => JSON.stringify([orderStore.get().draft, gateStore.get().draft, lightStore.get().draft, freshStore.get().draft, mirrorsStore.get().draft, placementStore.get().orders, placementStore.get().picks, agentsPickStore.get(),
  Object.entries(nodeEditsStore.get()).map(([name, edit]) => [name, edit.draft])]);
const EDIT_STORES = [orderStore, gateStore, lightStore, freshStore, mirrorsStore, placementStore, agentsPickStore, nodeEditsStore] as const;

// What the foot says where changes apply by themselves, before one was made.
const AT_ONCE_SAYS: Partial<Record<Cat, string>> = {
  password: "The password has its own buttons, and applies at once.", twofactor: "2FA has its own steps, and applies at once.",
  icon: "A switch here applies at once.", logo: "A pick applies at once, for every browser.", look: "A choice applies at once, in this browser.",
};

interface Props { at: Place; unsaved: Set<string>; asking: boolean; onKeep: () => void; onClose: () => void }

export function SettingsFoot({ at, unsaved, asking, onKeep, onClose }: Props) {
  const { cat } = at;
  const token = useStore(tokenStore);
  const order = useStore(orderStore);
  const { saving, failed, said } = useSave(), appliedSaid = useStore(appliedStore);
  // "Reset to defaults" asked for, on this place: moving to another category, or any edit,
  // takes it back, so a Yes never resets from another pane or drops an edit made since.
  const here = `${cat}:${at.part ?? ""}`;
  const [armedAt, setArmedAt] = useState<string | null>(null);
  const [seen, setSeen] = useState(here);
  if (seen !== here) { setSeen(here); setArmedAt(null); }  // left the place: coming back is not asked again
  const armed = armedAt === here;
  const setArmed = (on: boolean) => setArmedAt(on ? here : null);
  useEffect(() => {
    if (!armed) return undefined;
    const start = editsNow();
    const check = () => { if (editsNow() !== start) setArmedAt(null); };
    const stops = EDIT_STORES.map((store) => (store as { subscribe(listener: () => void): () => void }).subscribe(check));
    return () => stops.forEach((stop) => stop());
  }, [armed]);
  const keep = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (armed || asking) keep.current?.focus(); }, [armed, asking]);
  const dirty = unsaved.size > 0;
  const where = unsavedWords(unsaved);
  if (asking) {
    return (
      <>
        <p role="alert" className="mr-auto flex-1 basis-col-m text-sm">
          <b className="font-semibold">Close without saving?</b> <span className="text-ink-2">The changes in {where} are dropped.</span>
        </p>
        <span className="flex gap-3">
          <Button tone="danger" onClick={() => { discardAll(); onClose(); }}>Discard and close</Button>
          <Button ref={keep} onClick={onKeep}>Keep editing</Button>
        </span>
      </>
    );
  }
  if (token === null && cat !== "look") {  // the server said its controls are off
    return <p className="mr-auto text-sm text-ink-2"><WithCode text={READ_ONLY} /></p>;
  }
  if (armed) {
    return (
      <>
        <p className="mr-auto flex-1 basis-col-s text-sm text-ink-2">Every level and rule goes; the line is first come, first served again.</p>
        <Button tone="danger" onClick={() => { setArmed(false); void resetRules(); }}>Yes, reset</Button>
        <Button ref={keep} onClick={() => setArmed(false)}>Keep rules</Button>
      </>
    );
  }
  // A failure of the category in view needs no name; any other is named.
  const problems = Object.entries(failed).map(([key, text]) => (key === cat || (key === "where" && at.part === WHERE_PART) || key === `node:${at.part}` ? text : `${failedName(key)}: ${text}`));
  if (order.problem && !failed.order && cat === "order") problems.unshift(order.problem);
  const plain = Boolean(order.body && isDefault(order.body));
  const own = appliedSaid ? <span role="status" className="inline-flex items-center gap-1 align-top font-medium text-ink-1"><Check aria-hidden className="size-icon-s text-passed" />{appliedSaid}</span> : null;
  const done = said ?? (cat === "order" ? order.said : null);
  return (
    <>
      <p className="mr-auto flex-1 basis-col-m text-sm text-ink-2">
        {problems.length ? <><span role="alert" className="font-medium text-ink-1">{problems.join(" ")}</span>{" "}</> : null}
        {saving ? <span role="status">Saving</span>
          : dirty ? <>{own} <span role="status"><b className="font-semibold text-ink-1">Unsaved changes</b> in {where}</span></>
          : own && !problems.length ? own
          : done && !problems.length ? <span role="status">{done}</span>
          : problems.length ? null
          : AT_ONCE.includes(cat) ? AT_ONCE_SAYS[cat]
          : cat === "order" && order.body ? orderNote(order.body)
          : cat === "data" ? "A switch waits for Save. Fetch now acts at once."
          : "A change applies once you save it."}
      </p>
      {/* The buttons keep together: on a phone Save never goes to a line of its own. */}
      {AT_ONCE.includes(cat) && !dirty && !saving ? null : <span className="flex gap-3">
        {dirty ? <Button tone="ghost" disabled={saving} onClick={discardAll}>Discard</Button>
          : cat === "order" && order.body ? <Button disabled={plain || saving} onClick={() => setArmed(true)}>Reset to defaults</Button> : null}
        <Button tone="primary" disabled={!dirty || saving} onClick={() => { forgetApplied(); void saveAll(); }}>Save</Button>
      </span>}
    </>
  );
}
