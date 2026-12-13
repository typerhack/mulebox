// "Order", at the end of the Jobs box's tab row while the queue is shown, opens the order of the line in a window
// (OrderWindow.tsx). Every Order button on the page opens the same rules; the one that opened
// the window gets the focus back when it closes, else another, else `home`.

import { ListOrdered } from "lucide-react";
import { useId, type RefObject } from "react";

import { isDirty } from "../../lib/order";
import { useStore } from "../../lib/store";
import { closeRules, openRules, orderStore } from "../../state/order";
import { Button } from "../../ui/Button";

const BUTTON = "data-order-button";

// The Order button the window was opened from, while it is on the page; else another; else `home`.
export function openerOf(from: string | null, home: RefObject<HTMLElement | null>): RefObject<HTMLElement | null> {
  return {
    get current() {
      const buttons = [...document.querySelectorAll<HTMLElement>(`[${BUTTON}]`)];
      return buttons.find((button) => button.getAttribute(BUTTON) === from) ?? buttons[0] ?? home.current;
    },
  };
}

export function OrderButton({ className }: { className?: string }) {
  const id = useId();
  const { body, draft, openedBy } = useStore(orderStore);
  const open = openedBy === id;
  const dirty = Boolean(body && draft && isDirty(body.rules, draft));
  return (
    <Button aria-haspopup="dialog" aria-expanded={open} {...{ [BUTTON]: id }}
      onClick={() => (open ? closeRules() : openRules(id))} className={className}>
      <ListOrdered aria-hidden className="size-icon-s" />Order
      {dirty && !openedBy && <span className="text-sm font-normal text-ink-2">, unsaved</span>}
    </Button>
  );
}
