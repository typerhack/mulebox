// The foot of the Order window: what the last change did, Save, and Reset, which asks twice
// as it drops every rule. Where this page has no controls it says how to change the rules.

import { useEffect, useRef, useState } from "react";

import { useStore } from "../../lib/store";
import { discardRules, orderStore, resetRules, saveRules } from "../../state/order";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";

const READ_ONLY = "This dashboard's controls are off, so the rules can only be read here. Change them with `mulebox queue rules`.";

export function OrderFoot({ readOnly, dirty, plain }: { readOnly: boolean; dirty: boolean; plain: boolean }) {
  const { busy, said, problem } = useStore(orderStore);
  const [armed, setArmed] = useState(false);
  const keep = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (armed) keep.current?.focus(); }, [armed]);
  if (readOnly) {
    return <p className="mr-auto text-sm text-ink-2">{problem && <b role="alert" className="font-medium text-ink-1">{problem} </b>}<WithCode text={READ_ONLY} /></p>;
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
  const saving = busy === "saving";
  return (
    <>
      <p className="mr-auto flex-1 basis-col-s text-sm text-ink-2">
        {problem ? <span role="alert" className="font-medium text-ink-1">{problem}</span>
          : saving ? <span role="status">Saving</span>
            : dirty ? <span role="status" className="font-semibold text-ink-1">Unsaved changes</span>
              : said ? <span role="status">{said}</span>
                : plain ? "These are the defaults: first come, first served." : "A change applies to the line once you save it."}
      </p>
      {/* The buttons keep together: on a phone Save never goes to a line of its own. */}
      <span className="flex gap-3">
        {dirty ? <Button tone="ghost" disabled={saving} onClick={discardRules}>Discard</Button>
          : <Button disabled={plain || saving} onClick={() => setArmed(true)}>Reset to defaults</Button>}
        <Button tone="primary" disabled={!dirty || saving} onClick={() => void saveRules()}>Save</Button>
      </span>
    </>
  );
}
