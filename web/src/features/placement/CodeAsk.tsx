// The code for the owner's own edit of where jobs go, asked under the list it changes.

import { farInDoubt, systemName } from "../../lib/placement";
import { AGENTS, keepEditing, usePlacement } from "../../state/placementEdits";
import { saveWithCode } from "../../state/settingsSave";
import { CodeBox } from "./CodeBox";

export function CodeAsk({ which }: { which: string }) {
  const state = usePlacement(), { body } = state;
  if (!body) return null;
  const old = body.systems[which]?.steps ?? [], edit = state.orders[which];
  const far = which === AGENTS ? [] : edit?.steps ? farInDoubt(old, edit.steps) : old.filter((step) => step.far);
  return (
    <CodeBox head={which === AGENTS ? "Agents could send more jobs away from home." : `More ${systemName(which)} jobs would leave home.`}
      far={far} week={body.week} busy={state.busy} problem={state.problem} send="Save with the code" back="Keep editing"
      onSend={async (code) => { await saveWithCode(code); }} onBack={keepEditing} />
  );
}
