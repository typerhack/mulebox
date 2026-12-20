// The list down the Settings window's left (option B of docs/design-system/m33/settings.html):
// each category its icon, its name and its state in words; the open one shows its parts under
// it, the Order's five as the Order window listed them, one line per node under Nodes and under
// Storage when there is more than one, and the lists under Docker mirrors (features/mirrors/MirrorParts.tsx). A line carries a dot while it holds an unsaved edit and a
// clock while a saved change waits for its node. On a phone it is the window's first screen.
// Under the categories, Remote access leads to its own page (M27.10, the owner's pick: the door
// to the page while the header shows nothing), saying whether away mode is on.

import { Archive, ChevronDown, ChevronRight, Clock, Folder, GitBranch, Globe, Hand, HardDrive, Layers, ListOrdered, Monitor, Bot,
         Server, Workflow, type LucideIcon } from "lucide-react";
import { useEffect } from "react";

import { AGENTS_LABEL } from "../../lib/asksText";
import { NODE_PART, summary } from "../../lib/mirrors";
import { KEYS_OF, CATS, CAT_NAMES, ORDER_PARTS, hasParts, type Cat, type OrderPart, type Place } from "../../lib/settingsCats";
import { NAMES as ORDER_NAMES, stateOf } from "../../lib/orderCategories";
import { ciWords, nodeWords, nodesWords, orderWords, retiringWords, storageWords } from "../../lib/settingsWords";
import { useLook } from "../../lib/prefs";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { useAgentsPick } from "../../state/agentsEdit";
import { asksStore } from "../../state/asks";
import { useGate } from "../../state/gateEdits";
import { listOf, listedProjects, useMirrors } from "../../state/mirrorEdits";
import { useNodeEdits, type NodeEdit } from "../../state/nodeEdits";
import { orderStore } from "../../state/order";
import { retireDraftStore, useRetired } from "../../state/retired";
import { railSays } from "../../lib/remote";
import { refreshRemote, remoteStore } from "../../state/remote";
import { routeStore } from "../../state/route";
import { cx } from "../../ui/cx";
import { MirrorParts } from "../mirrors/MirrorParts";

const ICONS: Record<Cat, LucideIcon> = { order: ListOrdered, nodes: Server, storage: HardDrive, retiring: Archive, ci: Workflow, mirrors: Layers, agents: Bot, look: Monitor };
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
  onRemote: () => void;           // leaves the window for the Remote access page
}

export function SettingsList({ base, open, current, machines, unsaved, phone, onPick, onRemote }: Props) {
  const route = useStore(routeStore), remote = useStore(remoteStore).body;
  useEffect(() => { if (!remoteStore.get().body) void refreshRemote(); }, []);
  const { body, draft } = useStore(orderStore);
  const edits = useNodeEdits(), gate = useGate(), look = useLook();
  const picked = useAgentsPick(), asked = useStore(asksStore).body?.agents;
  const agents = picked ?? asked;
  const retired = useRetired().body?.auto ?? null, retireDraft = useStore(retireDraftStore);
  const mirrors = useMirrors();
  const many = machines.length > 1;
  const pending = (cat: "nodes" | "storage") => machines.filter((m) => pendingIn(cat, m, edits[m.name])).length;
  const single = machines[0];
  const says: Record<Cat, string> = {
    order: orderWords(body, draft),
    nodes: many ? nodesWords(machines.length, pending("nodes")) : single ? nodeWords(single, edits[single.name]) : "No node yet",
    storage: many ? nodesWords(machines.length, pending("storage")) : single ? storageWords(single, edits[single.name]) : "No node yet",
    retiring: retiringWords(retired, retireDraft.draft),
    ci: ciWords(gate.body, gate.draft),
    mirrors: summary(mirrors.body, mirrors.body ? listOf(mirrors, NODE_PART) : null, listedProjects(mirrors).filter((p) => listOf(mirrors, p).length).length),
    agents: agents ? AGENTS_LABEL[agents] : "Reading",
    look: `${word(look.mode)}, ${word(look.meters)} meters`,
  };
  const dotOf = (cat: Cat) => cat === "ci" || cat === "agents" || cat === "retiring" ? unsaved.has(cat) : [...unsaved].some((place) => place.startsWith(`${cat}:`));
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
        <Line id={`${base}-remote`} icon={Globe} name="Remote access" says={railSays(route, remote)} phone={phone}
          current={false} dot={false} clock={false} onClick={onRemote} />
      </div>
    </nav>
  );
}
