// "Order", at the end of the Jobs box's tab row while the queue is shown: a shortcut into the
// Settings window, at Order (features/settings/). The focus comes back to it when the window
// closes. While the rules hold an edit not yet saved, it says so.

import { ListOrdered } from "lucide-react";

import { isDirty } from "../../lib/order";
import { useStore } from "../../lib/store";
import { orderStore } from "../../state/order";
import { Button } from "../../ui/Button";
import { useOpener } from "../settings/useOpener";

export function OrderButton({ className }: { className?: string }) {
  const { ref, expanded, open } = useOpener({ cat: "order" });
  const { body, draft } = useStore(orderStore);
  const dirty = Boolean(body && draft && isDirty(body.rules, draft));
  return (
    <Button ref={ref} aria-haspopup="dialog" aria-expanded={expanded} onClick={open} className={className}>
      <ListOrdered aria-hidden className="size-icon-s" />Order
      {dirty && !expanded && <span className="text-sm font-normal text-ink-2">, unsaved</span>}
    </Button>
  );
}
