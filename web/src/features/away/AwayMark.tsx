// In the place of the remote-access mark (header/RouteMark.tsx) on a page opened away from home: that
// it comes through the relay, or, while the node does not answer, that it does not. Pressed, not
// hovered, so that it works on a phone: a panel says what the page shows, what it leaves out and
// where that is, and leads to this dev machine's Remote access page (M36,
// docs/design-system/m36/permission.html, Opened from away).

import { Globe, Route, Unplug } from "lucide-react";
import { useRef, useState } from "react";

import type { Away } from "../../lib/away";
import { useStore } from "../../lib/store";
import { connStore, healthStore } from "../../state/live";
import { LinkButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { FloatPanel } from "../../ui/Float";
import { REMOTE_HREF } from "../header/RouteMark";
import { Command } from "../remote/Command";

const Part = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <div className="grid gap-1"><h4 className="text-sm font-semibold">{title}</h4><div className="grid gap-1 text-sm text-ink-2">{children}</div></div>
);

export function AwayMark({ at, phone }: { at: Away; phone?: boolean }) {
  const [open, setOpen] = useState(false), button = useRef<HTMLButtonElement>(null);
  const lost = useStore(connStore).state === "lost", why = useStore(healthStore).problem;
  const Icon = lost ? Unplug : Route, me = at.device ?? "this dev machine";
  const text = lost ? `${at.node} does not answer through the relay${why ? `: ${why}` : ""}` : `From ${at.node} through the relay`;
  return (
    <>
      <button ref={button} type="button" aria-haspopup="dialog" aria-expanded={open} aria-label={text} onClick={() => setOpen(!open)}
        className={cx("away-mark inline-flex h-ctl-icon flex-none items-center justify-center gap-1 rounded-m border text-sm font-medium whitespace-nowrap transition-colors",
                      "hover:border-ink-1 hover:bg-surface-3 open:border-ink-1 open:bg-surface-3",
                      phone ? "h-ctl-s w-ctl-s" : "px-2", lost ? "border-warning bg-warning-soft text-ink-1" : "border-line-strong bg-surface-1 text-ink-1")}>
        <Icon aria-hidden className={cx("status-icon size-icon", lost && "text-warning")} />
        {!phone && <span>{lost ? "No answer" : "Through the relay"}</span>}
      </button>
      {open && (
        <FloatPanel className="away-pop" title="Opened from away" opener={button} onClose={() => setOpen(false)}
          foot={<LinkButton href={REMOTE_HREF} onClick={() => setOpen(false)}><Globe aria-hidden className="size-icon-s" />Remote access</LinkButton>}>
          <div className="grid gap-4">
            {lost && <p role="status">{text}.</p>}
            <p>This dashboard comes from {me} itself, through the relay. It shows {me}'s projects, cancels the jobs it sent, and changes what it may do from away.</p>
            <Part title="Left out here"><p>Settings, storage, statistics, the password, and the controls of other jobs and of the nodes.</p></Part>
            <Part title="Where they are"><p>On {at.node}'s own dashboard, opened on your home network with</p><Command text="mulebox dashboard open" /></Part>
          </div>
        </FloatPanel>
      )}
    </>
  );
}
