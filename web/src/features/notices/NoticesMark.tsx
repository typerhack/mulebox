// The notices mark in the header and the panel it opens (docs/design-system/m33/notices.html,
// option A, the user's pick). The mark says how many notices wait and how bad the worst is: an
// octagon for what is dangerous, a triangle for a warning, a bell with the count when only
// someone's own choices wait (a pause, a hold), and a quiet bell when nothing does, so what was
// hidden or done lately can still be opened. The panel lists every notice with its action.
// "Done lately" is listed and not counted. A mark or a row anywhere on the page can open it
// (state/notices.ts, `openNotices`).

import { Bell, OctagonAlert, TriangleAlert, type LucideIcon } from "lucide-react";
import { useEffect, useRef } from "react";

import { tallyText, type Level } from "../../lib/notices";
import { plural } from "../../lib/format";
import { useStore } from "../../lib/store";
import { markRef, openStore, showHidden } from "../../state/notices";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { FloatPanel } from "../../ui/Float";
import { Tip } from "../../ui/Tip";
import { NoticesList } from "./NoticesList";
import { useNotices } from "./useNotices";

const LOOK: Record<Level, { Icon: LucideIcon; tone: string }> = {
  danger: { Icon: OctagonAlert, tone: "text-danger" }, warning: { Icon: TriangleAlert, tone: "text-warning" },
  calm: { Icon: Bell, tone: "text-ink-1" },
};

export function NoticesMark() {
  const { shown, put, tally } = useNotices();
  const open = useStore(openStore);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    markRef.current = button.current;
    return () => { markRef.current = null; openStore.set(false); };
  }, []);
  const said = tallyText(tally), look = tally.worst ? LOOK[tally.worst] : null;
  return (
    <>
      <Tip text={said}>
        <button ref={button} type="button" aria-haspopup="dialog" aria-expanded={open} aria-label={`Notices: ${said}`}
          onClick={() => openStore.set(!open)}
          className={cx("notices-mark inline-flex h-ctl-icon flex-none items-center justify-center gap-1 rounded-m border text-sm font-semibold transition-colors",
                        "hover:border-ink-1 hover:bg-surface-3 open:border-ink-1 open:bg-surface-3 touch:h-ctl-touch",
                        look ? "border-line-strong bg-surface-1 px-2" : "w-ctl-icon border-transparent text-ink-2 touch:w-ctl-touch")}>
          {look ? <look.Icon aria-hidden className={cx("status-icon size-icon", look.tone)} /> : <Bell aria-hidden className="size-icon" />}
          {tally.count > 0 && <span className="num">{tally.count}</span>}
        </button>
      </Tip>
      {open && (
        <FloatPanel title="Notices" note={said} opener={button} onClose={() => openStore.set(false)} className="notices-pop"
          foot={put.length > 0 && (
            <>
              <p className="mr-auto text-sm text-ink-2">{plural(put.length, "notice")} hidden until tomorrow</p>
              <Button tone="ghost" onClick={showHidden}>Show hidden</Button>
            </>
          )}>
          <NoticesList shown={shown} />
        </FloatPanel>
      )}
    </>
  );
}
