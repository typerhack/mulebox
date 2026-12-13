// The list down the Order window's left side (design-system/m33/order-2.html, option D): the
// categories in their two groups, each with its state in words and a dot while it holds an
// unsaved edit, so what orders the line is read before anything is opened. The open one is
// `aria-current`, and the pane is labelled by it. On a phone it is the window's first screen,
// each entry with a chevron, and opening one shows that category alone with a way back.

import { ChevronRight, Folder, GitBranch, Hand, ListOrdered, Workflow, type LucideIcon } from "lucide-react";

import { GROUPS, NAMES, stateOf, type Category } from "../../lib/orderCategories";
import type { Rules, RulesBody } from "../../lib/types";

const ICONS: Record<Category, LucideIcon> = {
  order: ListOrdered, rules: Hand, projects: Folder, branches: GitBranch, github: Workflow,
};

export const entryId = (base: string, category: Category) => `${base}-cat-${category}`;

interface Props {
  base: string;                  // the ids the entries and the pane share
  body: RulesBody;
  draft: Rules;
  current: Category | null;      // none while a search shows what it found, or on a phone's list
  dirty: Set<Category>;
  phone: boolean;
  onPick: (category: Category) => void;
}

export function OrderCategories({ base, body, draft, current, dirty, phone, onPick }: Props) {
  return (
    <nav aria-label="Order of the line, by category" className="order-rail">
      <div className="order-rail-in">
      {GROUPS.map((group) => (
        <section key={group.name} aria-label={group.name} className="grid gap-1">
          <h3 className="order-rail-h">{group.name}</h3>
          {group.categories.map((category) => {
            const Icon = ICONS[category], said = stateOf(category, draft, body);
            return (
              <button key={category} id={entryId(base, category)} type="button" className="order-cat" data-category={category}
                aria-current={category === current ? "true" : undefined} onClick={() => onPick(category)}>
                <Icon aria-hidden className="size-icon" />
                <b>{NAMES[category]}</b>
                <span className="inline-flex items-center gap-2">
                  {dirty.has(category) && <span className="order-dot" role="img" aria-label="unsaved changes" />}
                  {phone && <ChevronRight aria-hidden className="size-icon-s text-ink-2" />}
                </span>
                <small>{said}</small>
              </button>
            );
          })}
        </section>
      ))}
      </div>
    </nav>
  );
}
