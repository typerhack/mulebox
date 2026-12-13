// The order of the line, in a window sorted into categories (design-system/m33/order-2.html,
// option D, the owner's pick; M33.2 with M16.11's choice): a list down the left in two groups,
// "How equals are ordered" (Order, Rules) and "Who goes first" (Projects, Branches, GitHub
// runs), each with its state in words and a dot while it holds an unsaved edit; one category
// open at a time on the right. One search in the window's head finds across projects, branches
// and workflows, and what it finds takes the pane's place. On a phone the list is the first
// screen, the search above it, and a category opens over it with a way back. Changes are a
// copy until Save, and say "Unsaved changes" until then; Reset asks twice, as it drops every
// rule. Where this page has no controls the window still opens, to read.
//
// One window (`OrderWindow`), mounted once where the lanes are, not in a lane: a lane goes when
// its last waiting job starts, and the open window and what is typed in it must not go with it.
// Closing gives the focus back to the Order button it was opened from, else to another, else to
// `home`. While open, it reads the rules again every few seconds, keeping what the viewer has
// not saved. Each change of screen starts at its top, and the focus goes where the next step is:
// the entry picked, on a phone the way back, and back again the entry that was open. Escape in
// a find that holds text clears it; the next one closes.

import { ChevronLeft, ListOrdered, Search } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type RefObject } from "react";

import { tokenStore } from "../../lib/api";
import { isDefault, isDirty, levelsSet } from "../../lib/order";
import { NAMES, unsaved, type Category } from "../../lib/orderCategories";
import { modeName } from "../../lib/orderMode";
import { useStore } from "../../lib/store";
import { REREAD_MS } from "../../lib/turns";
import type { RulesBody } from "../../lib/types";
import { closeRules, isReading, loadRules, orderStore } from "../../state/order";
import { clearOnEscape } from "../../ui/clearOnEscape";
import { useMedia } from "../../ui/useMedia";
import { Window } from "../../ui/Window";
import { openerOf } from "./OrderButton";
import { OrderCategories, entryId } from "./OrderCategories";
import { OrderFoot } from "./OrderFoot";
import { OrderPane } from "./OrderPane";

const PHONE = "(max-width: 760px)";

// The line as it is ordered now, by what is stored: never by an edit not yet saved.
function noteOf(body: RulesBody): string {
  if (isDefault(body)) return "Defaults: first come, first served, moved by hand with the arrows.";
  const name = modeName(body.rules.mode);
  if (!name) return "Rules are on. Each waiting row says why it stands where it does.";
  return body.rules.mode === "arrival" && !levelsSet(body.rules) ? `${name}: first come, first served, moved by hand with the arrows.`
    : `${name}. Each waiting row says why it stands where it does.`;
}

function Find({ value, onChange }: { value: string; onChange: (typed: string) => void }) {
  return (
    <label className="relative w-full max-w-col-l min-w-0">
      <span className="sr-only">Find a project, branch or workflow</span>
      <Search aria-hidden className="pointer-events-none absolute inset-y-0 left-2 my-auto size-icon-s text-ink-2" />
      <input type="search" value={value} placeholder="Find a project, branch or workflow" autoComplete="off" spellCheck={false}
        onChange={(event) => onChange(event.target.value)} onKeyDown={(event) => clearOnEscape(event, value, () => onChange(""))}
        className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 pr-2 pl-7 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
    </label>
  );
}

export function OrderWindow({ home }: { home: RefObject<HTMLElement | null> }) {
  const base = useId();
  const token = useStore(tokenStore);
  const { body, draft, problem, closed, busy, openedBy } = useStore(orderStore);
  const opener = useMemo(() => openerOf(openedBy, home), [openedBy, home]);
  const phone = useMedia(PHONE, false);
  const [category, setCategory] = useState<Category>("order");
  const [listed, setListed] = useState(true);  // a phone shows the list, not a category
  const [typed, setTyped] = useState("");
  const [focus, setFocus] = useState<"entry" | "back" | null>(null);
  const split = useRef<HTMLDivElement>(null);
  const shown = openedBy !== null;
  const searching = Boolean(typed.trim());
  useEffect(() => closeRules, []);  // the lanes went (another tab): the window does not wait for them
  useEffect(() => {
    if (!shown) return;
    const timer = setInterval(() => { if (!document.hidden && !isReading()) void loadRules(); }, REREAD_MS);
    return () => clearInterval(timer);
  }, [shown]);
  useEffect(() => { if (!shown) { setCategory("order"); setListed(true); setTyped(""); } }, [shown]);
  useEffect(() => { split.current?.parentElement?.scrollTo?.({ top: 0 }); }, [category, listed, searching]);
  useEffect(() => {
    if (!focus) return;
    const within = split.current;
    const target = focus === "back" ? within?.querySelector<HTMLElement>("[data-back]") : document.getElementById(entryId(base, category));
    target?.focus();
    setFocus(null);
  }, [focus, base, category]);
  if (!shown) return null;
  const readOnly = !token || closed;
  const saving = busy === "saving";
  const dirty = Boolean(body && draft && isDirty(body.rules, draft));
  const pick = (next: Category) => { setCategory(next); setListed(false); setTyped(""); setFocus(phone ? "back" : "entry"); };
  const back = phone && !listed && !searching;
  const find = <Find value={typed} onChange={setTyped} />;
  return (
    <Window title={back ? (category === "rules" ? "Rules, strongest first" : NAMES[category]) : "Order of the line"} top icon={<ListOrdered aria-hidden className="size-icon" />} bare
      opener={opener} onClose={closeRules} note={body && !back ? noteOf(body) : null} tools={body && !phone ? find : null}
      foot={body && draft ? <OrderFoot readOnly={readOnly} dirty={dirty} plain={isDefault(body)} /> : null}>
      {body && draft ? (
        <div ref={split} className="order-split">
          {back ? (
            <div className="order-back">
              <button type="button" data-back className="inline-flex items-center gap-1 text-sm font-medium text-ink-1 underline"
                onClick={() => { setListed(true); setFocus("entry"); }}>
                <ChevronLeft aria-hidden className="size-icon-s" />Every category
              </button>
            </div>
          ) : phone ? <div className="order-back">{find}</div> : null}
          {(!phone || (listed && !searching)) && (
            <OrderCategories base={base} body={body} draft={draft} current={searching || (phone && listed) ? null : category}
              dirty={unsaved(body.rules, draft)} phone={phone} onPick={pick} />
          )}
          {(!phone || !listed || searching) && (
            <OrderPane base={base} category={category} query={searching ? typed : undefined} body={body} draft={draft}
              readOnly={readOnly} busy={saving} onPick={pick} />
          )}
        </div>
      ) : problem ? <p role="alert" className="p-4 font-medium">{problem}</p>
        : <p role="status" className="p-4 text-ink-2">Loading the rules</p>}
    </Window>
  );
}
