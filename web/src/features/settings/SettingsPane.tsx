// The right side of the Settings window: one category, under its name and one sentence that
// ends with where a change lands, holding only settings. Order keeps the Order window's own
// pane (features/order/OrderPane.tsx), whose five parts are picked in the list.

import { House } from "lucide-react";

import { tokenStore } from "../../lib/api";
import { CAT_NAMES, SAYS, type OrderPart, type Place } from "../../lib/settingsCats";
import { NEW_PART, NODE_PART } from "../../lib/mirrors";
import { WHERE_NAME, WHERE_PART } from "../../lib/placement";
import { NAMES as ORDER_NAMES } from "../../lib/orderCategories";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { orderStore } from "../../state/order";
import { BarIconPane, BarIconSays } from "../baricon/BarIconPane";
import { FreshPane } from "../fresh/FreshPane";
import { GatePane } from "../gate/GatePane";
import { LightPane } from "../light/LightPane";
import { LogoPane } from "../logo/LogoPane";
import { MirrorsPane } from "../mirrors/MirrorsPane";
import { OrderPane } from "../order/OrderPane";
import { PasswordPane, PasswordSays } from "../password/PasswordPane";
import { OneNode, WherePane } from "../placement/WherePane";
import { TwoFactorPane } from "../twofactor/TwoFactorPane";
import { RetiringPane } from "../retired/RetiringPane";
import { AgentsPane } from "./AgentsPane";
import { BrowserPane } from "./BrowserPane";
import { NodePane } from "./NodePane";

// The pane's title, also the window's on a phone, where the list is left for it.
export function paneTitle(at: Place): string {
  if (at.cat === "order") return at.part === "rules" ? "Rules, strongest first" : ORDER_NAMES[(at.part ?? "order") as OrderPart];
  if (at.cat === "nodes") return at.part === WHERE_PART ? WHERE_NAME : at.part ?? CAT_NAMES.nodes;
  if (at.cat === "storage") return at.part ? `Storage on ${at.part}` : CAT_NAMES.storage;
  if (at.cat === "mirrors") return at.part === NEW_PART ? "A project's own list" : at.part && at.part !== NODE_PART ? at.part : "Every node";
  return CAT_NAMES[at.cat];
}

function OrderSide({ base, part, onPick }: { base: string; part: OrderPart; onPick: (at: Place) => void }) {
  const { body, draft, problem, busy, closed } = useStore(orderStore);
  const token = useStore(tokenStore);
  if (!body || !draft) {
    return problem ? <p role="alert" className="p-4 font-medium">{problem}</p> : <p role="status" className="p-4 text-ink-2">Loading the rules</p>;
  }
  return <OrderPane base={base} category={part} body={body} draft={draft} readOnly={!token || closed} busy={busy === "saving"}
    onPick={(next) => onPick({ cat: "order", part: next })} />;
}

interface Props { base: string; at: Place; machines: Machine[]; onPick: (at: Place) => void }

export function SettingsPane({ base, at, machines, onPick }: Props) {
  if (at.cat === "order") return <OrderSide base={base} part={(at.part ?? "order") as OrderPart} onPick={onPick} />;
  const headId = `${base}-pane-h`;
  const machine = machines.find((m) => m.name === at.part);
  const where = at.cat === "nodes" && at.part === WHERE_PART;
  const node = !where && (at.cat === "nodes" || at.cat === "storage");
  return (
    <section aria-labelledby={headId} className="set-pane" data-ground={node || undefined}>
      <header className="grid gap-1">
        <h3 id={headId} className="flex flex-wrap items-center gap-2 text-base font-semibold max-md:sr-only">
          {paneTitle(at)}
          {node && machine?.host && (
            <span className="inline-flex items-center gap-1 text-sm font-normal text-ink-2"><House aria-hidden className="size-icon-s" />Dashboard host</span>
          )}
        </h3>
        <p className="max-w-read text-sm text-ink-2">{at.cat === "password" ? <PasswordSays /> : at.cat === "icon" ? <BarIconSays /> : SAYS[at.cat](at.part ?? "")}</p>
      </header>
      {at.cat === "nodes" && machine && machines.length === 1 && <OneNode name={machine.name} />}
      {where ? <WherePane machines={machines} />
        : node ? (machine ? <NodePane cat={at.cat as "nodes" | "storage"} machine={machine} />
        : <p className="text-ink-2">No node has checked in yet.</p>)
        : at.cat === "ci" ? <GatePane /> : at.cat === "light" ? <LightPane part={at.part} /> : at.cat === "data" ? <FreshPane key={at.part} part={at.part} /> : at.cat === "mirrors" ? <MirrorsPane part={at.part ?? NODE_PART} onPick={onPick} /> : at.cat === "agents" ? <AgentsPane /> : at.cat === "password" ? <PasswordPane /> : at.cat === "twofactor" ? <TwoFactorPane /> : at.cat === "icon" ? <BarIconPane /> : at.cat === "logo" ? <LogoPane /> : at.cat === "retiring" ? <RetiringPane /> : <BrowserPane />}
    </section>
  );
}
