// The order of the line, in a window with two sides (design-system/m33/order.html, option B,
// the user's pick; M33.2 with M16.11's choice): the order choice across the top, a sentence
// each; the switches always in sight on the left; the levels on the right, with a search.
// Changes are a copy until Save, and say "Unsaved" until then; Reset asks twice, as it drops
// every rule. Where this page has no controls the window still opens, to read.
//
// One window (`OrderWindow`), mounted once where the lanes are, not in a lane: a lane goes when
// its last waiting job starts, and the open window and what is typed in it must not go with it.
// Closing gives the focus back to the Order button it was opened from, else to another, else to
// `home`. While open, it reads the rules again every few seconds, keeping what the viewer has
// not saved.

import { ListOrdered } from "lucide-react";
import { useEffect, useMemo, type RefObject } from "react";

import { tokenStore } from "../../lib/api";
import { isDefault, isDirty, levelsSet } from "../../lib/order";
import { modeName } from "../../lib/orderMode";
import { useStore } from "../../lib/store";
import { REREAD_MS } from "../../lib/turns";
import type { RulesBody } from "../../lib/types";
import { closeRules, isReading, loadRules, orderStore } from "../../state/order";
import { Window } from "../../ui/Window";
import { openerOf } from "./OrderButton";
import { OrderChoice } from "./OrderChoice";
import { OrderFoot } from "./OrderFoot";
import { OrderLevels } from "./OrderLevels";
import { OrderRules } from "./OrderRules";

// The line as it is ordered now, by what is stored: never by an edit not yet saved.
function noteOf(body: RulesBody): string {
  if (isDefault(body)) return "Defaults: first come, first served, moved by hand with the arrows.";
  const name = modeName(body.rules.mode);
  if (!name) return "Rules are on. Each waiting row says why it stands where it does.";
  return body.rules.mode === "arrival" && !levelsSet(body.rules) ? `${name}: first come, first served, moved by hand with the arrows.`
    : `${name}. Each waiting row says why it stands where it does.`;
}

export function OrderWindow({ home }: { home: RefObject<HTMLElement | null> }) {
  const token = useStore(tokenStore);
  const { body, draft, problem, closed, busy, openedBy } = useStore(orderStore);
  const opener = useMemo(() => openerOf(openedBy, home), [openedBy, home]);
  const shown = openedBy !== null;
  useEffect(() => closeRules, []);  // the lanes went (another tab): the window does not wait for them
  useEffect(() => {
    if (!shown) return;
    const timer = setInterval(() => { if (!document.hidden && !isReading()) void loadRules(); }, REREAD_MS);
    return () => clearInterval(timer);
  }, [shown]);
  if (!shown) return null;
  const readOnly = !token || closed;
  const saving = busy === "saving";
  const dirty = Boolean(body && draft && isDirty(body.rules, draft));
  return (
    <Window title="Order of the line" icon={<ListOrdered aria-hidden className="size-icon" />} bare opener={opener} onClose={closeRules}
      note={body ? noteOf(body) : null}
      foot={body && draft ? <OrderFoot readOnly={readOnly} dirty={dirty} plain={isDefault(body)} /> : null}>
      {body && draft ? (
        <>
          {body.modes && draft.mode && <OrderChoice body={body} draft={draft} readOnly={readOnly || saving} />}
          <div className="order-panes">
            <OrderRules body={body} draft={draft} readOnly={readOnly || saving} />
            <OrderLevels body={body} draft={draft} readOnly={readOnly} busy={saving} />
          </div>
        </>
      ) : problem ? <p role="alert" className="p-4 font-medium">{problem}</p>
        : <p role="status" className="p-4 text-ink-2">Loading the rules</p>}
    </Window>
  );
}
