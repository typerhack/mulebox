// The list down the Settings window's left (option B of docs/design-system/m33/settings.html):
// each category its icon, its name and its state in words; the open one shows its parts under
// it, the Order's five as the Order window listed them, one line per node under Nodes and under
// Storage when there is more than one (Where jobs go before them under Nodes), and the lists under Docker mirrors (features/mirrors/MirrorParts.tsx). A line carries a dot while it holds an unsaved edit and a
// clock while a saved change waits for its node. On a phone it is the window's first screen.

import { Archive, ChevronDown, ChevronRight, Clock, Feather, Folder, GitBranch, Hand, HardDrive, Layers, ListOrdered, LockKeyhole, Monitor, Bot,
         PanelTop, Server, RefreshCw, ShieldCheck, Stamp, Workflow, type LucideIcon } from "lucide-react";

import { AGENTS_LABEL } from "../../lib/asksText";
import { barIconWords } from "../../lib/barIcon";
import { freshWords } from "../../lib/freshData";
import { lightWords } from "../../lib/light";
import { NODE_PART, summary } from "../../lib/mirrors";
import { KEYS_OF, CATS, CAT_NAMES, ORDER_PARTS, hasParts, type Cat, type OrderPart, type Place } from "../../lib/settingsCats";
import { NAMES as ORDER_NAMES, stateOf } from "../../lib/orderCategories";
import { WHERE_NAME, WHERE_PART, whereWords } from "../../lib/placement";
import { passwordWords } from "../../lib/password";
import { twoFactorWords } from "../../lib/twoFactor";
import { ciWords, nodeWords, nodesWords, orderWords, retiringWords, storageWords } from "../../lib/settingsWords";
import { logoOf } from "../../lib/logos";
import { useLogo, useLook } from "../../lib/prefs";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { useAgentsPick } from "../../state/agentsEdit";
import { asksStore } from "../../state/asks";
import { useBarIcon } from "../../state/barIcon";
import { offNow, useFresh } from "../../state/freshEdits";
import { useGate } from "../../state/gateEdits";
import { lightNow, useLight } from "../../state/lightEdits";
import { useMachines } from "../../state/live";
import { listOf, listedProjects, useMirrors } from "../../state/mirrorEdits";
import { useNodeEdits, type NodeEdit } from "../../state/nodeEdits";
import { orderStore } from "../../state/order";
import { usePassword } from "../../state/password";
import { useTwoFactor } from "../../state/twoFactor";
import { usePlacement } from "../../state/placementEdits";
import { retireDraftStore, useRetired } from "../../state/retired";
import { cx } from "../../ui/cx";
import { MirrorParts } from "../mirrors/MirrorParts";

const ICONS: Record<Cat, LucideIcon> = { order: ListOrdered, nodes: Server, storage: HardDrive, retiring: Archive, ci: Workflow, light: Feather, data: RefreshCw, mirrors: Layers, agents: Bot, password: LockKeyhole, twofactor: ShieldCheck, icon: PanelTop, logo: Stamp, look: Monitor };
const PART_ICONS: Record<OrderPart, LucideIcon> = { order: ListOrdered, rules: Hand, projects: Folder, branches: GitBranch, github: Workflow };
const word = (text: string) => text[0].toUpperCase() + text.slice(1);

export const entryId = (base: string, cat: Cat, part?: string) => `${base}-${cat}${part ? `-${part}` : ""}`;

// Whether a saved change of `cat` waits for the node.
function pendingIn(cat: "nodes" | "storage", machine: Machine, edit: NodeEdit | undefined): boolean {
  const view = edit?.view;
  if (!view) return cat === "nodes" && Boolean(machine.settings_pending);
  return Object.entries(view.pending ?? {}).some(([key, value]) =>
    (KEYS_OF[cat] as readonly string[]).includes(key) && value !== view.current?.[key as keyof typeof view.current]);
}

interface LineProps { id: string; icon?: LucideIcon; name: string; says: string; current: boolean; expanded?: boolean;
                      dot: boolean; clock: boolean; phone: boolean; sub?: boolean; onClick: () => void }

function Line({ id, icon: Icon, name, says, current, expanded, dot, clock, phone, sub, onClick }: LineProps) {
  return (
    <button id={id} type="button" className={cx("set-cat", sub && "sub")} aria-current={current ? "true" : undefined}
      aria-expanded={expanded} onClick={onClick}>
      {Icon && <Icon aria-hidden className="size-icon" />}
      <b>{name}</b>
      <span className="inline-flex items-center gap-2">
        {clock && <Clock role="img" aria-label="a change waits for the node" className="status-icon size-icon-s text-queued" />}
        {dot && <span className="set-dot" role="img" aria-label="unsaved changes" />}
        {phone && (expanded ? <ChevronDown aria-hidden className="size-icon-s text-ink-2" /> : <ChevronRight aria-hidden className="size-icon-s text-ink-2" />)}
      </span>
      <small>{says}</small>
    </button>
  );
}

interface Props {
  base: string;
  open: Place;                    // the category open, and its part
  current: boolean;               // the open place is marked (not while searching, nor on a phone's list)
  machines: Machine[];
  unsaved: Set<string>;
  phone: boolean;
  onPick: (at: Place) => void;
}

export function SettingsList({ base, open, current, machines, unsaved, phone, onPick }: Props) {
  const { body, draft } = useStore(orderStore);
  const edits = useNodeEdits(), gate = useGate(), look = useLook();
  const picked = useAgentsPick(), asked = useStore(asksStore).body?.agents;
  const agents = picked ?? asked;
  const retired = useRetired().body?.auto ?? null, retireDraft = useStore(retireDraftStore);
  const fresh = useFresh(), panel = useMachines();
  const light = useLight(), mirrors = useMirrors(), placement = usePlacement();
  const password = usePassword().body, twoFactor = useTwoFactor().body, barIcon = useBarIcon().body, logo = useLogo();
  const many = machines.length > 1;
  const pending = (cat: "nodes" | "storage") => machines.filter((m) => pendingIn(cat, m, edits[m.name])).length;
  const single = machines[0];
  const says: Record<Cat, string> = {
    order: orderWords(body, draft),
    nodes: many ? nodesWords(machines.length, pending("nodes")) : single ? nodeWords(single, edits[single.name]) : "No node yet",
    storage: many ? nodesWords(machines.length, pending("storage")) : single ? storageWords(single, edits[single.name]) : "No node yet",
    retiring: retiringWords(retired, retireDraft.draft),
    ci: ciWords(gate.body, gate.draft),
    light: lightWords(light.body, lightNow(light).off, lightNow(light).slots),
    data: freshWords(panel?.machines ?? null, offNow(fresh, panel?.data_off), Date.now() / 1000, panel?.data_off),
    mirrors: summary(mirrors.body, mirrors.body ? listOf(mirrors, NODE_PART) : null, listedProjects(mirrors).filter((p) => listOf(mirrors, p).length).length),
    agents: agents ? AGENTS_LABEL[agents] : "Reading",
    password: passwordWords(password),
    twofactor: twoFactorWords(twoFactor),
    icon: barIconWords(barIcon),
    logo: logoOf(logo).name,
    look: `${word(look.mode)}, ${word(look.meters)} meters`,
  };
  const dotOf = (cat: Cat) => cat === "ci" || cat === "light" || cat === "data" || cat === "agents" || cat === "retiring" ? unsaved.has(cat) : [...unsaved].some((place) => place.startsWith(`${cat}:`));
  return (
    <nav aria-label="Settings, by category" className="set-rail">
      <div className="set-rail-in">
        {CATS.map((cat) => {
          const parts = hasParts(cat, machines.length), opened = open.cat === cat;
          const node = !many && (cat === "nodes" || cat === "storage") ? single : undefined;
          return (
            <div key={cat} className="grid gap-1">
              <Line id={entryId(base, cat)} icon={ICONS[cat]} name={CAT_NAMES[cat]} says={says[cat]} phone={phone}
                current={current && opened && !parts} expanded={parts ? opened : undefined} dot={dotOf(cat)}
                clock={node ? pendingIn(cat as "nodes" | "storage", node, edits[node.name]) : (cat === "nodes" || cat === "storage") && pending(cat) > 0}
                onClick={() => onPick({ cat })} />
              {parts && opened && (
                <div role="group" aria-label={`${CAT_NAMES[cat]}, its parts`} className="grid gap-1">
              {cat === "order" && body && draft && ORDER_PARTS.map((part) => (
                <Line key={part} id={entryId(base, cat, part)} icon={PART_ICONS[part]} name={ORDER_NAMES[part]} says={stateOf(part, draft, body)}
                  sub phone={phone} current={current && open.part === part} dot={unsaved.has(`order:${part}`)} clock={false}
                  onClick={() => onPick({ cat, part })} />
              ))}
              {cat === "mirrors" && <MirrorParts line={(entry, at) => (
                <Line key={entry.part} id={entryId(base, cat, entry.part)} icon={entry.icon} name={entry.name} says={entry.says} sub phone={phone}
                  current={current && open.part === entry.part} dot={unsaved.has(`mirrors:${entry.part}`)} clock={false} onClick={() => onPick(at)} />
              )} />}
              {cat === "nodes" && (
                <Line id={entryId(base, cat, WHERE_PART)} name={WHERE_NAME} says={whereWords(placement.body)} sub phone={phone}
                  current={current && open.part === WHERE_PART} dot={unsaved.has(`nodes:${WHERE_PART}`)} clock={false} onClick={() => onPick({ cat, part: WHERE_PART })} />
              )}
              {cat !== "order" && cat !== "mirrors" && machines.map((machine) => (
                <Line key={machine.name} id={entryId(base, cat, machine.name)} name={machine.name} sub phone={phone}
                  says={cat === "nodes" ? nodeWords(machine, edits[machine.name]) : storageWords(machine, edits[machine.name])}
                  current={current && open.part === machine.name} dot={unsaved.has(`${cat}:${machine.name}`)}
                  clock={pendingIn(cat as "nodes" | "storage", machine, edits[machine.name])} onClick={() => onPick({ cat, part: machine.name })} />
              ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </nav>
  );
}
