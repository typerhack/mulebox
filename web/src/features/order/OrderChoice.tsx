// The order choice across the top of the Order window (design-system/m33/order.html, option
// B): Arrival, Quick jobs first or Custom, side by side with a sentence each, so every choice
// is read before one is picked. A radio group: Tab reaches the chosen one, the arrows move it.
// Only the modes the coordinator lists are offered (docs/design.md, Order modes).

import { useRef } from "react";

import { MODES } from "../../lib/orderMode";
import type { Rules, RulesBody } from "../../lib/types";
import { pickMode } from "../../state/order";
import { radioMove } from "../../ui/Segmented";
import { QuickSet } from "./QuickSet";

export function OrderChoice({ body, draft, readOnly }: { body: RulesBody; draft: Rules; readOnly: boolean }) {
  const group = useRef<HTMLDivElement>(null);
  const modes = MODES.filter(({ id }) => body.modes?.includes(id));
  const chosen = modes.findIndex(({ id }) => id === draft.mode);
  const move = (event: React.KeyboardEvent, from: number) => {
    const to = radioMove(event.key, from, modes.length);
    if (to < 0 || readOnly) return;
    event.preventDefault();
    pickMode(modes[to].id);
    group.current?.querySelectorAll<HTMLElement>("[role=radio]")[to]?.focus();
  };
  return (
    <section aria-label="The order choice" className="grid gap-3 px-4 pt-2 pb-4">
      <div ref={group} role="radiogroup" aria-label="Order of the line" className="choice">
        {modes.map(({ id, name, says }, index) => (
          <button key={id} type="button" role="radio" aria-checked={index === chosen} disabled={readOnly}
            tabIndex={index === chosen || (chosen < 0 && index === 0) ? 0 : -1}
            onClick={() => pickMode(id)} onKeyDown={(event) => move(event, index)}>
            <span aria-hidden className="seg-ring" data-on={index === chosen || undefined} />
            <span><b>{name}</b><small>{says}</small></span>
          </button>
        ))}
      </div>
      {draft.mode === "quick" && <QuickSet body={body} draft={draft} readOnly={readOnly} />}
    </section>
  );
}
