// A boxed line in place, where something is explained or wrong: its icon, words, and what helps under
// them. `warn` and `stop` are said as an alert.

import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cx } from "../../ui/cx";

const TONE = { box: "", warn: "text-warning", stop: "text-danger" };

export function Note({ tone = "box", Icon, children }: { tone?: keyof typeof TONE; Icon: LucideIcon; children: ReactNode }) {
  return (
    <div className="rl-note" data-tone={tone} role={tone === "box" ? undefined : "alert"}>
      <Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", TONE[tone])} />
      <div>{children}</div>
    </div>
  );
}
