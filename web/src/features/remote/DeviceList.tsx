// The devices in a list with the chosen one beside it (M36, option C of
// docs/design-system/m36/permission.html): the first is open from the start, so nothing has to be
// opened to see or change what a device may do. On a phone the list is a strip above.

import type { LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

export interface DeviceItem { id: string; icon: LucideIcon; name: string; lines: string[]; pane: () => ReactNode }

export function DeviceList({ items, foot }: { items: DeviceItem[]; foot?: ReactNode }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const open = items.find((item) => item.id === chosen) ?? items[0];
  return (
    <div className="dv">
      <nav className="grid min-w-0 content-start gap-3" aria-label="Devices">
        <div className="dv-list">
          {items.map(({ id, icon: Icon, name, lines }) => (
            <button key={id} type="button" className="dv-item" aria-current={id === open?.id} onClick={() => setChosen(id)}>
              <Icon aria-hidden className="mt-hair size-icon-s text-ink-2" /><b className="truncate font-semibold">{name}</b>
              {lines.map((line) => <small key={line}>{line}</small>)}
            </button>
          ))}
        </div>
        {foot}
      </nav>
      {open && <section key={open.id} className="grid min-w-0 content-start gap-3" aria-label={open.name}>{open.pane()}</section>}
    </div>
  );
}

// The head of the pane: the device, what may be done with it as a whole, and its facts in a line.
export function PaneHead({ icon: Icon, name, facts, children }: { icon: LucideIcon; name: string; facts: ReactNode; children?: ReactNode }) {
  return (
    <header className="grid gap-1">
      <div className="flex min-h-ctl flex-wrap items-center gap-2">
        <Icon aria-hidden className="size-icon flex-none text-ink-2" /><h3 className="min-w-0 flex-1 text-lg font-semibold wrap-anywhere">{name}</h3>{children}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">{facts}</div>
    </header>
  );
}
