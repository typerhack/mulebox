// The Add field under a list of image sources: what is typed is checked as the node checks it
// (lib/mirrors.ts), the reason under the field while it is typed and Add off until it can be
// used. Added, the source goes to the end of the list's own sources; Save sends it.

import { CircleAlert, Plus } from "lucide-react";
import { useId, useState } from "react";

import { addable, listName } from "../../lib/mirrors";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { clearOnEscape } from "../../ui/clearOnEscape";
import { cx } from "../../ui/cx";

interface Props { part: string; own: string[]; onAdd: (source: string) => void }

export function AddSource({ part, own, onAdd }: Props) {
  const [typed, setTyped] = useState("");
  const whyId = useId();
  const found = addable(typed, own);
  const why = "why" in found ? found.why : "";
  const add = () => {
    if (!("source" in found)) return;
    onAdd(found.source);
    setTyped("");
  };
  const label = `Add a mirror to ${listName(part)}`;
  return (
    <form className="grid gap-1" onSubmit={(event) => { event.preventDefault(); add(); }}>
      <div className="flex gap-2">
        <label className={cx("mir-field", why && "bad")}>
          <Plus aria-hidden className="size-icon-s flex-none text-ink-2" />
          <span className="sr-only">{label}</span>
          <input type="text" value={typed} placeholder="Add a mirror, such as mirror.example.com" autoComplete="off" spellCheck={false}
            aria-invalid={Boolean(why)} aria-describedby={why ? whyId : undefined}
            onChange={(event) => setTyped(event.target.value)} onKeyDown={(event) => clearOnEscape(event, typed, () => setTyped(""))} />
        </label>
        <Button type="submit" disabled={!("source" in found)}>Add</Button>
      </div>
      {why && (
        <p id={whyId} role="alert" className="flex items-start gap-1 text-sm text-danger">
          <CircleAlert aria-hidden className="mt-hair size-icon-s flex-none" /><span><WithCode text={why} codeClassName="text-ink-1" /></span>
        </p>
      )}
    </form>
  );
}
