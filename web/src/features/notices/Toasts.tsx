// Toasts: what just happened, bottom right, with Undo where there is one (an answer given, a
// project kept, a pause lifted, a boost that moved to another job). One goes by itself after a
// while, not while the pointer or the focus is on it; what matters longer is also under "Done
// lately" in the notices.

import { CircleCheck, X } from "lucide-react";
import { useEffect, useState } from "react";

import { useStore } from "../../lib/store";
import { dropSaid, dropToast, toastStore, type Said } from "../../state/notices";
import { Button, IconButton, LinkButton } from "../../ui/Button";

export const TOAST_MS = 8000;

function Toast({ said }: { said: Said }) {
  const [held, setHeld] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const stays = held || busy || problem !== null;
  useEffect(() => {
    if (stays) return;
    const timer = setTimeout(() => dropToast(said.id), TOAST_MS);
    return () => clearTimeout(timer);
  }, [stays, said.id]);
  const undoIt = said.undo && (async () => {
    setBusy(true);
    const failed = await said.undo?.();
    setBusy(false);
    if (failed) setProblem(failed); else dropSaid(said.id);
  });
  const hold = { onPointerEnter: () => setHeld(true), onPointerLeave: () => setHeld(false),
                 onFocus: () => setHeld(true), onBlur: () => setHeld(false) };
  return (
    <div {...hold} className="flex items-start gap-2 rounded-m border border-line-strong bg-surface-1 py-2 pr-2 pl-3 shadow-menu dark:bg-surface-2">
      <CircleCheck aria-hidden className="status-icon mt-px size-icon flex-none text-passed" />
      <div className="grid min-w-0 flex-1 gap-1">
        <p className="wrap-anywhere"><strong className="font-semibold">{said.head}</strong>{said.rest && <> <span className="text-ink-2">{said.rest}</span></>}</p>
        {problem && <p role="alert" className="text-sm font-semibold">Not undone. {problem}</p>}
        {(undoIt || said.link) && (
          <div className="flex flex-wrap gap-2">
            {undoIt && <Button disabled={busy} onClick={() => void undoIt()}>Undo</Button>}
            {said.link && <LinkButton tone="ghost" href={said.link.href} onClick={() => dropToast(said.id)}>{said.link.text}</LinkButton>}
          </div>
        )}
      </div>
      <IconButton small label="Close" className="border-transparent bg-transparent" onClick={() => dropToast(said.id)}>
        <X aria-hidden className="size-icon-s" />
      </IconButton>
    </div>
  );
}

export function Toasts() {
  const toasts = useStore(toastStore);
  return (
    <div role="status" aria-label="What just happened" className="toasts">
      {toasts.map((said) => <Toast key={said.id} said={said} />)}
    </div>
  );
}
