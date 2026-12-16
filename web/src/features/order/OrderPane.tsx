// The Order category of the Settings window (design-system/m33/order-2.html, option D, moved into
// docs/design-system/m33/settings.html, B): the open part under its heading and one sentence, or
// what a search found across projects, branches and workflows. Order holds the choice and what it sets, with a way to the
// rules; Rules the ladder of switches; the other three the levels of their kind.

import { Rabbit, Repeat, Timer, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { KINDS, NAMES, type Category } from "../../lib/orderCategories";
import { SWITCH_WORDS, inForce, modeName, type SwitchName } from "../../lib/orderMode";
import type { Rules, RulesBody } from "../../lib/types";
import { OrderChoice } from "./OrderChoice";
import { OrderLevels } from "./OrderLevels";
import { OrderRules } from "./OrderRules";

interface Props {
  base: string;
  category: Category;
  query?: string;           // the window's search, when something is typed
  body: RulesBody;
  draft: Rules;
  readOnly: boolean;
  busy: boolean;
  onPick: (category: Category) => void;
}

const SAYS: Record<Category, string> = {
  order: "How jobs of the same level are ordered. Pick one; levels count under all three.",
  rules: "Each rule only breaks the ties of the one above it.",
  projects: "A project's level counts for its agent jobs and its GitHub runs alike.",
  branches: "By name or pattern. The exact name wins, else the longest pattern that matches.",
  github: "First every GitHub run against jobs from dev machines, then one workflow against another, by its name as GitHub gives it.",
};
const SWITCHES: [SwitchName, LucideIcon][] = [["quick_lane", Rabbit], ["fair_turns", Repeat], ["shortest_first", Timer]];

// What the choice sets, one mark a switch, and the way to change them.
function Sets({ draft, onPick }: { draft: Rules; onPick: (category: Category) => void }) {
  const on = inForce(draft);
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-3 text-sm text-ink-2">
      <span className="font-medium text-ink-1">{modeName(draft.mode)} {draft.mode === "custom" ? "has" : "sets"}</span>
      {SWITCHES.map(([name, Icon]) => (
        <span key={name} className={`inline-flex items-center gap-1 ${on[name] ? "text-ink-1" : ""}`}>
          <Icon aria-hidden className="size-icon-s" />{SWITCH_WORDS[name][0].toUpperCase() + SWITCH_WORDS[name].slice(1)} {on[name] ? "on" : "off"}
        </span>
      ))}
      <button type="button" className="ml-auto font-medium text-ink-1 underline" onClick={() => onPick("rules")}>The rules</button>
    </div>
  );
}

export function OrderPane({ base, category, query, body, draft, readOnly, busy, onPick }: Props) {
  const headId = `${base}-pane-h`;
  const locked = readOnly || busy;
  const across = query !== undefined;
  let content: ReactNode;
  if (across) {
    content = <OrderLevels key="across" body={body} draft={draft} readOnly={readOnly} busy={busy} kinds={[]} query={query} labelledBy={headId} />;
  } else if (category === "order") {
    content = body.modes && draft.mode ? (
      <><OrderChoice body={body} draft={draft} readOnly={locked} /><Sets draft={draft} onPick={onPick} /></>
    ) : (
      <p className="text-sm text-ink-2">
        This node orders by its switches alone, with no choice to pick.{" "}
        <button type="button" className="font-medium text-ink-1 underline" onClick={() => onPick("rules")}>The rules</button>
      </p>
    );
  } else if (category === "rules") {
    // "N set" opens the levels: the first category holding one, else Projects.
    const first: Category = Object.keys(draft.projects).some((name) => draft.projects[name]) ? "projects"
      : Object.keys(draft.branches).some((name) => draft.branches[name]) ? "branches"
        : draft.github || Object.keys(draft.workflows).some((name) => draft.workflows[name]) ? "github" : "projects";
    content = <OrderRules body={body} draft={draft} readOnly={locked} labelledBy={headId} onLevels={() => onPick(first)} />;
  } else {
    content = <OrderLevels key={category} body={body} draft={draft} readOnly={readOnly} busy={busy} kinds={KINDS[category]} labelledBy={headId} />;
  }
  return (
    <section aria-labelledby={headId} className="set-pane">
      <header className="grid gap-1">
        <h3 id={headId} className={across ? "text-base font-semibold" : "text-base font-semibold max-md:sr-only"}>
          {across ? `Found for "${query.trim()}"` : category === "rules" ? "Rules, strongest first" : NAMES[category]}
        </h3>
        {!across && <p className="max-w-read text-sm text-ink-2">{SAYS[category]} For every node.</p>}
      </header>
      {content}
    </section>
  );
}
