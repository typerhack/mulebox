// What a node offers, asked for from its row in the Machines box (docs/design-system/m33/
// machines-box.html): one line to press, or its icon alone in a short row, and the panel beside the
// box with the labels as typed. On the Machines page the line opens them in a row under the machine.

import { ChevronRight, Tags } from "lucide-react";
import type { RefObject } from "react";

import { plural } from "../../lib/format";
import { offerGroups, offersLine } from "../../lib/offers";
import type { Machine } from "../../lib/types";
import { IconButton } from "../../ui/Button";
import { CopyWords } from "../../ui/Copy";
import { cx } from "../../ui/cx";
import { FloatPanel } from "../../ui/Float";

export interface Ask { asked: boolean; onAsk: (button: HTMLButtonElement) => void }

const HELD = "Held back until its check passes";

function Line({ machine, asked, onAsk, below, children }: Ask & { machine: Machine; below?: string; children: React.ReactNode }) {
  return (
    <button type="button" aria-haspopup={below ? undefined : "dialog"} aria-controls={below && asked ? below : undefined}
      aria-expanded={asked} title={`What ${machine.name} offers`} onClick={(event) => onAsk(event.currentTarget)}
      className="flex min-h-ctl-s w-full items-center gap-2 rounded-m border border-line-strong bg-surface-1 px-2 py-1 text-left text-sm text-ink-2 transition-colors hover:border-ink-1 hover:bg-surface-3 open:border-ink-1 open:bg-surface-3 touch:min-h-ctl-touch">
      <Tags aria-hidden className="size-icon-s flex-none" />
      <span className="min-w-0 flex-1">{children}</span>
      <ChevronRight aria-hidden className={cx("size-icon-s flex-none", below && asked && "rotate-90")} />
    </button>
  );
}

// In the box it only leads to the labels, as they matter when someone writes a .mulebox.yml. On the
// Machines page, `below` is the id of the row they open in, and the line names the first of them.
export const OffersLine = ({ machine, below, ...ask }: Ask & { machine: Machine; below?: string }) => (machine.capabilities.length ? (
  <Line machine={machine} below={below} {...ask}>
    {below ? offersLine(machine) : <><strong className="font-semibold text-ink-1">What it offers</strong>, {plural(machine.capabilities.length, "label")}</>}
  </Line>
) : null);

export const OffersButton = ({ machine, asked, onAsk }: Ask & { machine: Machine }) => (machine.capabilities.length ? (
  <IconButton small label={`What ${machine.name} offers`} aria-haspopup="dialog" aria-expanded={asked}
    onClick={(event) => onAsk(event.currentTarget)}>
    <Tags aria-hidden className="size-icon-s" />
  </IconButton>
) : null);

// Every label as typed, under its heading.
const OffersGroups = ({ machine, className }: { machine: Machine; className?: string }) => (
  <div className={cx("grid gap-4", className)}>
    {offerGroups(machine).map((group) => (
      <section key={group.head} aria-label={group.head} className="grid content-start gap-1">
        <h4 className="font-semibold">{group.head}</h4>
        <p className="text-sm text-ink-2">{group.note}</p>
        <p className="flex flex-wrap gap-x-2 gap-y-1">
          {group.offers.map((offer) => (
            <code key={offer.label} title={offer.held ? HELD : offer.word} aria-label={offer.held ? `${offer.label}, held back` : undefined}
              className={cx("rounded-s border border-line bg-surface-2 px-1 text-xs whitespace-nowrap", offer.held && "text-ink-3 line-through")}>{offer.label}</code>
          ))}
        </p>
      </section>
    ))}
  </div>
);

const CopyLabels = ({ machine }: { machine: Machine }) => <CopyWords text={machine.capabilities.join("\n")}>Copy the labels</CopyWords>;

export const OffersBelow = ({ machine }: { machine: Machine }) => (
  <div className="grid justify-items-start gap-4 py-2">
    <OffersGroups machine={machine} className="w-full sm:grid-cols-2 lg:grid-cols-3" /><CopyLabels machine={machine} />
  </div>
);

interface Props { machine: Machine; opener: RefObject<HTMLElement | null>; onClose: () => void }

export function OffersPanel({ machine, opener, onClose }: Props) {
  return (
    <FloatPanel title={`What ${machine.name} offers`} opener={opener} onClose={onClose} className="offers-pop"
      note={<>{plural(machine.capabilities.length, "label")}. A job asks for one with <code>needs:</code> in its <code>.mulebox.yml</code>.</>}
      foot={(
        <>
          <span className="mr-auto"><CopyLabels machine={machine} /></span>
          <a href="#/machines" onClick={onClose} className="inline-flex items-center text-sm font-medium touch:min-h-ctl-touch">Every node on the Machines page</a>
        </>
      )}>
      <OffersGroups machine={machine} />
    </FloatPanel>
  );
}
