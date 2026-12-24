// What a node offers, under plain headings (the owner's pick 2026-12-24, option A of
// docs/design-system/m33/machines-box.html): a label is what a job types after `needs:`, and many
// are mulebox's own feature names, which nobody looks for. A label this page does not know, one
// the owner put in node.toml or a newer mulebox's, is said as it is, under "Also".

import type { Machine } from "./types";

export interface Offer { label: string; word: string; held: boolean }
export interface OfferGroup { head: string; note: string; offers: Offer[] }

const GROUPS: [string, string, [string, string][]][] = [
  ["Runs", "What a job can be built and tested on.",
    [["linux", "Linux"], ["macos", "macOS"], ["docker", "Docker"], ["compose-v1", "Compose"], ["playwright", "Playwright"],
     ["xcode", "Xcode"], ["simulator", "Simulator"]]],
  ["Package caches", "Kept on the node, so a job downloads only what is new.",
    [["cache-npm", "npm"], ["cache-pnpm", "pnpm"], ["cache-pip", "pip"], ["cache-composer", "Composer"],
     ["cache-cocoapods", "CocoaPods"], ["cache-spm", "Swift packages"]]],
  ["Toolchains", "On the node, or installed by it the first time a job pins one.",
    [["toolchain-go", "Go"], ["toolchain-python", "Python"], ["toolchain-uv", "uv"], ["toolchain-bun", "bun"]]],
  ["Keeping jobs apart", "How far a job is shut off from the node and from other jobs.",
    [["isolated", "isolated"], ["unisolated", "unisolated"], ["walled", "walled"], ["walled-build", "walled builds"],
     ["walled-compose", "walled Compose"], ["fresh-v1", "fresh CI runners"]]],
  ["mulebox's own", "Features mulebox asks of a node by itself. Nobody types these.",
    [["job-slices", "job slices"], ["project-retire", "retiring projects"], ["upgrade-release-v1", "upgrades from a release"]]],
];
const VERSIONED = /^(node|pnpm|python|go|uv|bun|java|ruby|php|rust)[ -]\d/;   // "node 22", written in node.toml
const ALSO = "Named by this node's owner, or newer than this page.";

const groupOf = (label: string) => (VERSIONED.test(label) ? "Toolchains" : label.startsWith("xcode") ? "Runs" : null);

export function offerGroups(machine: Machine): OfferGroup[] {
  const withheld = machine.state === "offline" ? [] : machine.health?.withheld ?? [];
  const known = new Set(GROUPS.flatMap(([, , items]) => items.map(([label]) => label)));
  const rest = machine.capabilities.filter((label) => !known.has(label));
  const offer = (label: string, word = label): Offer => ({ label, word, held: withheld.includes(label) });
  const groups = GROUPS.map(([head, note, items]) => ({
    head, note,
    offers: [...items.filter(([label]) => machine.capabilities.includes(label)).map(([label, word]) => offer(label, word)),
             ...rest.filter((label) => groupOf(label) === head).map((label) => offer(label))],
  }));
  const also = rest.filter((label) => groupOf(label) === null).map((label) => offer(label));
  return [...groups, { head: "Also", note: ALSO, offers: also }].filter((group) => group.offers.length);
}

// The one line of a row: what it runs, and how many more labels there are.
export function offersLine(machine: Machine): string {
  const [first] = offerGroups(machine);
  if (!first) return "";
  const more = machine.capabilities.length - first.offers.length;
  return `${first.offers.map((o) => o.word).join(", ")}${more ? ` and ${more} more` : ""}`;
}
