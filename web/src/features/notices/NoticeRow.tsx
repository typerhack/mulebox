// One notice: its level's icon, what is the case in bold, what to do in plain words, who asked
// where that matters, its actions, and a way to hide it where it may be hidden. The same row is
// stacked in the panel and laid out along one line on the page (the line kept in sight for what
// stops work), which its parts learn from `WideContext`.

import { X, type LucideIcon } from "lucide-react";
import { createContext, useContext, type ReactNode } from "react";

import type { Level, NoticeFacts } from "../../lib/notices";
import { hide } from "../../state/notices";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";

export interface Notice extends NoticeFacts {
  Icon: LucideIcon;
  tone?: string;          // the icon's colour, when it is not its level's
  content: ReactNode;     // a NoticeBody
  bare?: boolean;         // the content draws its own icon and box (Storage's question)
}

export const WideContext = createContext(false);
const TONE: Record<Level, string> = { danger: "text-danger", warning: "text-warning", calm: "text-ink-1" };
export const toneOf = (notice: Pick<Notice, "level" | "tone">) => notice.tone ?? TONE[notice.level];

interface BodyProps { head: ReactNode; rest?: ReactNode; who?: ReactNode; children?: ReactNode }
// `children` are the actions: under the words in the panel, at the line's end on the page.
export function NoticeBody({ head, rest, who, children }: BodyProps) {
  const wide = useContext(WideContext);
  const words = (
    <p className={cx("min-w-0 wrap-anywhere", wide && !who && "flex-1 basis-col-l")}>
      <strong className="font-semibold">{head}</strong>{rest && <> <span className="text-ink-2">{rest}</span></>}
    </p>
  );
  if (!wide) {
    return (
      <div className="grid min-w-0 gap-1">
        {words}{who}
        {children && <div className="flex min-w-0 flex-wrap items-center gap-2 pt-1">{children}</div>}
      </div>
    );
  }
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
      {who ? <div className="grid min-w-0 flex-1 basis-col-l gap-1">{words}{who}</div> : words}
      {children && <div className="flex min-w-0 flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

export const NoticeIcon = ({ notice }: { notice: Notice }) => (
  <notice.Icon aria-hidden className={cx("status-icon mt-px size-icon flex-none", toneOf(notice))} />
);

export function NoticeRow({ notice }: { notice: Notice }) {
  return (
    <li className="flex min-w-0 items-start gap-2 border-line py-2 not-first:border-t">
      {!notice.bare && <NoticeIcon notice={notice} />}
      <div className="min-w-0 flex-1">{notice.content}</div>
      {notice.hideable && (
        <IconButton small label="Hide for now" tip="Hide for now. It comes back tomorrow if it still holds, and at once if it gets worse"
          className="-my-1 border-transparent bg-transparent" onClick={() => hide(notice.id, notice.level)}>
          <X aria-hidden className="size-icon-s" />
        </IconButton>
      )}
    </li>
  );
}
