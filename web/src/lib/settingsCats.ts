// The categories of the Settings window (M33.11; docs/design-system/m33/settings.html, option B,
// the owner's pick): one list down the window's left, the open category showing its parts under
// it. A place in the window is a category and, for some, a part: one of the Order's five, or a
// node under Nodes (with "Where jobs go" first, once there are two) and under Storage, or a list under Docker mirrors (every node's, a project's,
// or "+" to give a project one). A new category (Retiring, M33.4) is one more entry here,
// one more pane and its own words.

import { HEALTH_KEYS, ROOM_KEYS, STORAGE_KEYS, type SettingKey } from "./nodeSettings";
import { WHERE_NAME, WHERE_PART } from "./placement";
import { NEW_PART, NODE_PART } from "./mirrors";
import type { Category as OrderPart } from "./orderCategories";

export type Cat = "order" | "nodes" | "storage" | "retiring" | "ci" | "light" | "data" | "mirrors" | "agents" | "password" | "twofactor" | "icon" | "logo" | "look";
export interface Place { cat: Cat; part?: string }
export type { OrderPart };

export const CATS: Cat[] = ["order", "nodes", "storage", "retiring", "ci", "light", "data", "mirrors", "agents", "password", "twofactor", "icon", "logo", "look"];
// Nothing in these waits for Save: each change is sent, or kept, as it is made.
export const AT_ONCE: readonly Cat[] = ["password", "twofactor", "icon", "logo", "look"];
export const CAT_NAMES: Record<Cat, string> = {
  order: "Order", nodes: "Nodes", storage: "Storage", retiring: "Retiring", ci: "GitHub CI", light: "Light jobs", data: "Fresh data", mirrors: "Docker mirrors", agents: "Agents", password: "Password", twofactor: "2FA", icon: "Bar icon", logo: "Logo", look: "This browser",
};
export const ORDER_PARTS: OrderPart[] = ["order", "rules", "projects", "branches", "github"];

// What each pane's sentence says, ending with where a change lands. Password's names the page's
// address (features/password/PasswordPane.tsx), Bar icon's the node (features/baricon/BarIconPane.tsx).
export const SAYS: Record<Exclude<Cat, "order" | "password" | "icon">, (node: string) => string> = {
  nodes: (node) => (node === WHERE_PART
    ? "A job goes to the first node in its system's order that can run it. If that node cannot start it within the wait, the next one may take it. Saved on the coordinator: counts from the next job."
    : `What ${node} takes on. Saved on ${node}: applies to its next job; running jobs keep their slot.`),
  storage: (node) => `How ${node} keeps its disk in check. Saved on ${node}: applies from its next cleanup; what you marked to keep is exempt from all of it.`,
  retiring: () => "A project with no finished job on any node for this long retires by itself: it leaves the everyday views and gives its space back, its history stays. Saved on the coordinator.",
  ci: () => "Smart: a project's CI asks the node whether exactly these files already passed the full job, and skips what did. Standard: every CI job runs. For every node.",
  light: () => "A light job hardly uses the node, so it runs beside its slots and takes none. mulebox finds them by itself: a job whose last 5 passed runs each averaged under one core. Switch one off to make it always take a slot. Saved on the coordinator: counts from the next job.",
  data: () => "What scans and tests need from the internet and what changes by itself. Each node fetches it between jobs, so no job or GitHub run waits for the download. The bar runs to the oldest its project allows; the mark is when the node fetches again.",
  mirrors: (part) => (part === NODE_PART
    ? "Every job's Docker Hub images are tried from these, from the top. Mirrors serve Docker Hub images only: an image of another registry, such as ghcr.io/example/app, comes from where its name says. Saved on the coordinator."
    : part === NEW_PART ? "A project's own list goes before every node's for that project's jobs. Saved on the coordinator."
    : `Jobs of ${part} try these for Docker Hub images, from the top: its own, then what is left of every node's list. Saved on the coordinator.`),
  agents: () => "What agents may do on every node. Saved on the coordinator.",
  twofactor: () => "A six-digit code from the authenticator app on your phone, asked for the few acts that must really be you. One secret, kept on the queue's node where jobs cannot read it. It has its own steps, and applies at once.",
  logo: () => "The mark beside the name, on the browser's tab and on the sign-in page. One for everyone who opens this dashboard: a pick shows at once in every browser.",
  look: () => "How this dashboard looks to you. Applies at once, in this browser only.",
};

// The node settings each node category holds; one save of a node sends both.
const NODE_KEYS: SettingKey[] = ["slots", "dev", "boosts", "downloads", "slices", "slice_weight", ...ROOM_KEYS, ...HEALTH_KEYS];
export const KEYS_OF: Record<"nodes" | "storage", readonly SettingKey[]> = { nodes: NODE_KEYS, storage: STORAGE_KEYS };

// A category whose parts are nodes lists them only when there is more than one.
export const NODE_CATS: Cat[] = ["nodes", "storage"];
export const hasParts = (cat: Cat, nodes: number) => cat === "order" || cat === "mirrors" || (NODE_CATS.includes(cat) && nodes > 1);

// The part a category opens on when none is named: the Order's first, Where jobs go under Nodes, the first node, every
// node's mirrors.
export function placeOf(at: Place, nodes: string[]): Required<Place> | Place {
  if (at.cat === "order") return { cat: "order", part: ORDER_PARTS.includes(at.part as OrderPart) ? at.part : "order" };
  if (at.cat === "mirrors") return { cat: "mirrors", part: at.part || NODE_PART };
  if (at.cat === "nodes" && nodes.length > 1 && (!at.part || at.part === WHERE_PART)) return { cat: "nodes", part: WHERE_PART };
  if (NODE_CATS.includes(at.cat)) return { cat: at.cat, part: at.part && nodes.includes(at.part) ? at.part : nodes[0] };
  return (at.cat === "light" || at.cat === "data") && at.part ? at : { cat: at.cat };  // the job, or the data, it was opened at
}

export const samePlace = (a: Place, b: Place) => a.cat === b.cat && (a.part ?? "") === (b.part ?? "");

// How a place is named where the window says what is unsaved or failed: "Storage of build-1".
export const placeName = (cat: Cat, node?: string) => (cat === "nodes" && node === WHERE_PART ? WHERE_NAME : node ? `${CAT_NAMES[cat]} of ${node}` : CAT_NAMES[cat]);

// "A, B and C".
export const listed = (words: string[]) => (words.length < 2 ? words.join("") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`);
