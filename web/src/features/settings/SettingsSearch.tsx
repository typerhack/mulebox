// What the Settings window's search found, in the pane's place: settings by their words, across
// every category and node, grouped by category, each with its control so it is changed where it
// is found, and Open for its place; then, as the Order window's search did, the projects,
// branches and workflows whose names hold what was typed, with their levels.

import { Server } from "lucide-react";
import { useId } from "react";

import { tokenStore } from "../../lib/api";
import { plural } from "../../lib/format";
import { CATS, CAT_NAMES, type Place } from "../../lib/settingsCats";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { orderStore } from "../../state/order";
import { OrderLevels } from "../order/OrderLevels";
import { finds, useFound } from "./found";

// The name with what was typed marked in it (`.hit`), as the levels' rows mark theirs.
function Marked({ text, typed }: { text: string; typed: string }) {
  const at = text.toLowerCase().indexOf(typed.trim().toLowerCase());
  if (!typed.trim() || at < 0) return <>{text}</>;
  const end = at + typed.trim().length;
  return <>{text.slice(0, at)}<mark className="hit">{text.slice(at, end)}</mark>{text.slice(end)}</>;
}

export function SettingsSearch({ typed, machines, headId, onOpen }: { typed: string; machines: Machine[]; headId: string; onOpen: (at: Place) => void }) {
  const levelsId = useId();
  const found = finds(useFound(machines), typed);
  const { body, draft, busy, closed } = useStore(orderStore);
  const can = Boolean(useStore(tokenStore)) && !closed;
  const cats = CATS.filter((cat) => found.some((item) => item.cat === cat));
  return (
    <div className="grid gap-4">
      <p role="status" className="text-sm text-ink-2">
        {found.length ? `${plural(found.length, "setting")} found for "${typed.trim()}", in ${cats.length === 1 ? "1 category" : `${cats.length} categories`}.`
          : `No setting has "${typed.trim()}" in its words.`}
      </p>
      {cats.map((cat) => (
        <section key={cat} aria-label={`Found in ${CAT_NAMES[cat]}`} className="grid gap-1">
          <h4 className="text-sm font-semibold text-ink-2">{CAT_NAMES[cat]}</h4>
          <ul className="border-t border-line">
            {found.filter((item) => item.cat === cat).map((item) => (
              <li key={item.key} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line py-2">
                <span className="grid min-w-0 flex-1 basis-col-m">
                  <span className="flex flex-wrap items-center gap-x-2">
                    {item.node && (
                      <span className="inline-flex items-center gap-1 text-sm text-ink-2">
                        <Server aria-hidden className="size-icon-s" />{item.node}
                      </span>
                    )}
                    <b className="font-semibold"><Marked text={item.name} typed={typed} /></b>
                  </span>
                  <small className="text-sm text-ink-2">{item.says}</small>
                </span>
                <span className="inline-flex flex-wrap items-center justify-end gap-3">
                  {item.control}
                  <button type="button" className="text-sm font-medium text-ink-1 underline" onClick={() => onOpen(item.at)}
                    aria-label={`Open ${item.name}${item.node ? ` of ${item.node}` : ""}`}>Open</button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {body && draft && (
        <section aria-labelledby={levelsId} className="grid gap-1">
          <h4 id={levelsId} className="text-sm font-semibold text-ink-2">Projects, branches and workflows</h4>
          <OrderLevels key="across" body={body} draft={draft} readOnly={!can} busy={busy === "saving"} kinds={[]} query={typed} labelledBy={headId} />
        </section>
      )}
    </div>
  );
}
