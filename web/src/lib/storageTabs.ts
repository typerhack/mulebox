// The parts of the Storage page (the user's pick, M33.3): tabs, each with an address of its
// own, so a notice or the ruler's legend can lead straight to one. `#/storage` is the Overview.
// Retired (M33.4) lists the projects retired now; it is the node's as much as any other's.

import type { PartKey } from "./storage";

export const STORAGE_TABS = ["overview", "projects", "caches", "docker", "history", "retired"] as const;
export type StorageTab = (typeof STORAGE_TABS)[number];

export const STORAGE_TAB_NAMES: Record<StorageTab, string> = {
  overview: "Overview", projects: "Projects", caches: "Caches and tools", docker: "Docker", history: "History",
  retired: "Retired",
};

export function storageTab(hash: string): StorageTab {
  const part = hash.replace(/^#\/?/, "").split("?")[0].split("/")[1];
  return STORAGE_TABS.find((tab) => tab === part) ?? "overview";
}
export const storageHref = (tab: StorageTab) => (tab === "overview" ? "#/storage" : `#/storage/${tab}`);

// Where each kind of the ruler is listed.
export const PART_TAB: Record<PartKey, StorageTab> = {
  folders: "projects", caches: "caches", tools: "caches", runners: "caches", other: "caches",
};
