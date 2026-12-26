// Every setting the Settings window's search can find, with the words it is found by (its name,
// its one sentence, its choices) and a control of its own, bound to the same edits as its pane:
// the order's choice and switches, each node's settings, GitHub CI's default and each project's
// mode, Docker mirrors' lists (by a project's name or a source in them, opened at that list), the
// Agents option, and this browser's choices. A project's CI row is found by the project's name too.

import type { ReactNode } from "react";

import { tokenStore } from "../../lib/api";
import { LOGOS } from "../../lib/logos";
import { AGENTS_SAYS } from "../../lib/asksText";
import { MODES, SWITCH_WORDS, inForce, type SwitchName } from "../../lib/orderMode";
import type { Cat, Place } from "../../lib/settingsCats";
import { useStore } from "../../lib/store";
import type { Machine } from "../../lib/types";
import { pickAgents, useAgentsPick } from "../../state/agentsEdit";
import { useAsksBody } from "../../state/asks";
import { switchHere, useBarIcon } from "../../state/barIcon";
import { COUNT_NAME, COUNT_SAYS } from "../../lib/barIcon";
import { DEFAULT, editGate, storedChoice, useGate, type Choice } from "../../state/gateEdits";
import { useLight } from "../../state/lightEdits";
import { listOf, listedProjects, useMirrors } from "../../state/mirrorEdits";
import { keyOf as dataKey, projectName, span } from "../../lib/freshData";
import { keyOf } from "../../lib/light";
import { NODE_PART } from "../../lib/mirrors";
import { WHERE_NAME, WHERE_PART, systemName } from "../../lib/placement";
import { editNode, useNodeEdits } from "../../state/nodeEdits";
import { editRules, flipSwitch, orderStore, pickMode } from "../../state/order";
import { stepsOf, usePlacement } from "../../state/placementEdits";
import { setMeters, setTheme, useLook } from "../../lib/prefs";
import { Segmented } from "../../ui/Segmented";
import { AGENTS_CHOICES, AGENTS_QUESTION } from "./AgentsPane";
import { BROWSER_SAYS, CPU_CHOICES, METER_CHOICES, THEME_CHOICES, kept } from "./BrowserPane";
import { NODE_FOUND } from "./foundNodes";
import { setCpuView, useCpuView } from "../top/CpuCores";

export interface FoundItem { key: string; cat: Cat; node?: string; name: string; says: string; words: string; control: ReactNode; at: Place }

const ON_OFF = [{ value: "on", label: "On" }, { value: "off", label: "Off" }];
const words = (...parts: (string | undefined)[]) => parts.filter(Boolean).join(" ").toLowerCase();
const CI_CHOICES = [{ value: "default", label: "Default" }, { value: "smart", label: "Smart" }, { value: "standard", label: "Standard" }];

function useOrderFound(can: boolean): FoundItem[] {
  const { body, draft, busy } = useStore(orderStore);
  if (!body || !draft) return [];
  const off = !can || busy === "saving";
  const on = inForce(draft);
  const items: FoundItem[] = [];
  const modes = MODES.filter(({ id }) => body.modes?.includes(id));
  if (modes.length && draft.mode) {
    items.push({ key: "order-mode", cat: "order", name: "Order of the line", says: "How jobs of the same level are ordered.",
      words: words("order of the line", ...modes.flatMap((mode) => [mode.name, mode.says])), at: { cat: "order", part: "order" },
      control: <Segmented small label="Order of the line" disabled={off} value={draft.mode} onChange={pickMode}
        choices={modes.map(({ id, name }) => ({ value: id, label: name }))} /> });
  }
  items.push({ key: "order-aging", cat: "order", name: "Aging", says: "Time in line adds a level, so nothing waits forever.",
    words: words("aging time waited level"), at: { cat: "order", part: "rules" },
    control: <Segmented small label="Aging" disabled={off} choices={ON_OFF} value={draft.aging_min > 0 ? "on" : "off"}
      onChange={(next) => editRules((rules) => ({ ...rules, aging_min: next === "on" ? body.rules.aging_min || body.defaults.aging_min || 30 : 0 }))} /> });
  const names: SwitchName[] = modes.length ? ["quick_lane", "fair_turns", "shortest_first"] : ["fair_turns", "shortest_first"];
  for (const name of names) {
    const word = SWITCH_WORDS[name][0].toUpperCase() + SWITCH_WORDS[name].slice(1);
    items.push({ key: `order-${name}`, cat: "order", name: word, says: "A rule of the line, among jobs of one level.",
      words: words(word, "rule switch"), at: { cat: "order", part: "rules" },
      control: <Segmented small label={word} disabled={off} choices={ON_OFF} value={on[name] ? "on" : "off"} onChange={(next) => flipSwitch(name, next === "on")} /> });
  }
  return items;
}

function useNodesFound(machines: Machine[]): FoundItem[] {
  const edits = useNodeEdits();
  return machines.flatMap((machine) => {
    const edit = edits[machine.name];
    if (!edit?.view?.current) return [];
    const ctx = { view: edit.view, draft: edit.draft, machine, off: !edit.view.editable || !edit.view.applies || edit.busy,
                  edit: (change: object) => editNode(machine.name, change) };
    return NODE_FOUND.filter((found) => edit.view?.current?.[found.key] !== undefined).map((found) => ({
      key: `${machine.name}-${found.key}`, cat: found.cat, node: machine.name, name: found.name, says: found.says(machine.name),
      words: words(found.name, found.says(machine.name), machine.name), at: { cat: found.cat, part: machine.name }, control: found.control(ctx),
    }));
  });
}

function useCiFound(can: boolean): FoundItem[] {
  const { body, draft, busy } = useGate();
  if (!body) return [];
  const off = !can || busy;
  const chosen = (project: string): Choice => draft[project] ?? storedChoice(body, project);
  return [
    { key: "ci-default", cat: "ci", name: "Node default", says: "Smart skips what already passed; Standard runs every CI job.",
      words: words("node default smart standard github ci"), at: { cat: "ci" },
      control: <Segmented small label="GitHub CI, the node default" disabled={off} value={chosen(DEFAULT)} choices={CI_CHOICES.slice(1)} onChange={(to) => editGate(DEFAULT, to as Choice)} /> },
    ...body.projects.map((p) => ({
      key: `ci-${p.project}`, cat: "ci" as const, name: p.project, says: "Its GitHub CI: the node default, Smart or Standard.",
      words: words(p.project, "smart standard github ci"), at: { cat: "ci" as const },
      control: <Segmented small label={`GitHub CI for ${p.project}`} disabled={off} value={chosen(p.project)} choices={CI_CHOICES} onChange={(to) => editGate(p.project, to as Choice)} />,
    })),
  ];
}

function useWhereFound(nodes: number): FoundItem[] {
  const state = usePlacement();
  if (!state.body || nodes < 2) return [];
  return Object.keys(state.body.systems).map((system) => {
    const list = stepsOf(state, system).map((step) => step.node), name = `${WHERE_NAME}, ${systemName(system)}`;
    return { key: `where-${system}`, cat: "nodes" as const, name, says: `Tried in this order: ${list.join(", ")}`,
      words: words(name, "order of nodes priority preferred fallback agent picks a node", ...list),
      at: { cat: "nodes" as const, part: WHERE_PART }, control: null };
  });
}

function useMirrorsFound(): FoundItem[] {
  const state = useMirrors();
  if (!state.body) return [];
  return [NODE_PART, ...listedProjects(state)].map((part) => {
    const node = part === NODE_PART, list = listOf(state, part);
    const name = node ? "Every node's mirrors" : `${part}'s own mirrors`;
    return { key: `mirrors-${part}`, cat: "mirrors" as const, name,
      says: list.length ? `Tried in this order: ${list.join(", ")}` : "Nothing of its own yet; it uses every node's list.",
      words: words(name, node ? "every node" : part, "docker mirror mirrors registry hub image pull", ...list),
      at: { cat: "mirrors" as const, part }, control: null };
  });
}

function useLightFound(): FoundItem[] {
  const { body } = useLight();
  if (!body) return [];
  const all = { key: "light", cat: "light" as const, name: "Light jobs", says: "Jobs that hardly use a node run beside its slots.",
    words: words("light jobs light place beside the slots feather", ...body.nodes.map((node) => node.name)), at: { cat: "light" as const }, control: null };
  return [all, ...body.jobs.map((job) => ({
    key: `light-${keyOf(job)}`, cat: "light" as const, name: `${job.project.replace("__", "/")} / ${job.job}`, says: job.text,
    words: words("light job", job.project, job.job, job.workflow ?? undefined), at: { cat: "light" as const, part: keyOf(job) }, control: null }))];
}

function freshFound(machines: Machine[]): FoundItem[] {
  const all = { key: "data", cat: "data" as const, name: "Fresh data", says: "What nodes fetch between jobs, so no run waits for it.",
    words: words("fresh data download scanner vulnerabilities list signatures model fetch now cache"), at: { cat: "data" as const }, control: null };
  const rows = new Map(machines.flatMap((machine) => machine.fresh_data ?? []).map((row) => [dataKey(row.project, row.name), row]));
  return [all, ...[...rows].map(([key, row]) => ({
    key: `data-${key}`, cat: "data" as const, name: `${projectName(row.project)} / ${row.name}`, says: `Fetched every ${span(row.every_s)}, at most ${span(row.max_age_s)} old.`,
    words: words("fresh data", row.project, row.name, row.fetch), at: { cat: "data" as const, part: key }, control: null }))];
}

function useOwnFound(): FoundItem[] {
  const { body } = useAsksBody(), { body: barIcon, busy: switching } = useBarIcon();
  const picked = useAgentsPick();
  const { mode, meters } = useLook();
  const [cpu] = useCpuView();
  const items: FoundItem[] = [
    { key: "look-theme", cat: "look", name: "Theme", says: BROWSER_SAYS.theme, words: words("theme dark light system", BROWSER_SAYS.theme), at: { cat: "look" },
      control: <Segmented small label="Theme" choices={THEME_CHOICES} value={mode} onChange={kept(setTheme)} /> },
    { key: "look-meters", cat: "look", name: "Meters", says: BROWSER_SAYS.meters, words: words("meters gauge rainbow auto", BROWSER_SAYS.meters), at: { cat: "look" },
      control: <Segmented small label="Meters" choices={METER_CHOICES} value={meters} onChange={kept(setMeters)} /> },
    { key: "look-cpu", cat: "look", name: "CPU box", says: BROWSER_SAYS.cpu, words: words("cpu box details compact cores", BROWSER_SAYS.cpu), at: { cat: "look" },
      control: <Segmented small label="CPU box" choices={CPU_CHOICES} value={cpu} onChange={kept(setCpuView)} /> },
  ];
  items.unshift({ key: "logo", cat: "logo", name: "Logo", says: "The mark by the name and on the tab, for every browser.",
    words: words("logo mark tab icon favicon every browser", ...LOGOS.map((logo) => logo.name)), at: { cat: "logo" }, control: null });
  if (barIcon) {
    items.unshift({ key: "icon-count", cat: "icon", name: COUNT_NAME, says: COUNT_SAYS, words: words(COUNT_NAME, COUNT_SAYS, "count slots tray bar icon"), at: { cat: "icon" },
      control: <Segmented small label={COUNT_NAME} disabled={!barIcon.editable || switching !== null} choices={ON_OFF} value={barIcon.show_count ? "on" : "off"}
        onChange={(next) => void switchHere("show_count", next === "on")} /> });
  }
  items.unshift({ key: "icon", cat: "icon", name: "Bar icon", says: "mulebox's icon in each machine's desktop bar.",
    words: words("bar icon tray menu bar desktop install hide show notifications", ...(barIcon?.machines ?? []).map((row) => row.name)), at: { cat: "icon" }, control: null });
  items.unshift({ key: "password", cat: "password", name: "Password", says: "One shared password for the dashboard on your network.",
    words: words("password sign in sign out everywhere browsers login lock access security 2fa"), at: { cat: "password" }, control: null });
  items.unshift({ key: "twofactor", cat: "twofactor", name: "2FA", says: "Codes from the authenticator app on your phone.",
    words: words("2fa two-factor codes authenticator app phone qr totp security"), at: { cat: "twofactor" }, control: null });
  if (body) {
    items.unshift({ key: "agents", cat: "agents", name: AGENTS_QUESTION, says: AGENTS_SAYS[picked ?? body.agents] ?? "",
      words: words("agents", AGENTS_QUESTION, ...AGENTS_CHOICES.map((choice) => choice.label)), at: { cat: "agents" },
      control: <Segmented small label="Agents" disabled={!body.editable} choices={AGENTS_CHOICES} value={picked ?? body.agents} onChange={pickAgents} /> });
  }
  return items;
}

// Everything findable, in the window's order of categories.
export function useFound(machines: Machine[]): FoundItem[] {
  const can = Boolean(useStore(tokenStore));
  const order = useOrderFound(can), nodes = useNodesFound(machines), where = useWhereFound(machines.length), ci = useCiFound(can), light = useLightFound(), fresh = freshFound(machines), mirrors = useMirrorsFound(), own = useOwnFound();
  return [...order, ...where, ...nodes.filter((item) => item.cat === "nodes"), ...nodes.filter((item) => item.cat === "storage"), ...ci, ...light, ...fresh, ...mirrors, ...own];
}

// What `typed` finds: every word of it in the item's words.
export function finds(items: FoundItem[], typed: string): FoundItem[] {
  const parts = typed.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return parts.length ? items.filter((item) => parts.every((part) => item.words.includes(part))) : [];
}
