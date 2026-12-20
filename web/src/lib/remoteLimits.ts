// The limits for each device on the Remote access page (M27.10 part 2): their ranges (the
// gateway's ceilings, crates/mulebox-gateway/src/limits.rs), the size of one upload in whole GB on
// the page and in bytes on the wire, and whether a change raises one. Raising asks the owner's
// code and lowering none; the gateway judges, the page only says which it expects.

import type { Limits } from "./remote";

export type LimitKey = keyof Limits;
export const GB = 1024 ** 3;   // the gateway counts an upload's size in binary gigabytes

export interface LimitSpec { key: LimitKey; label: string; unit: string; units?: string; max: number }
export const LIMIT_SPECS: LimitSpec[] = [
  { key: "sessions", label: "Sessions", unit: "session", max: 64 },
  { key: "uploads", label: "Uploads at once", unit: "upload", max: 16 },
  { key: "upload_bytes", label: "Size of one upload, in GB", unit: "GB", units: "GB", max: 16 },
  { key: "queued_jobs", label: "Jobs waiting in line", unit: "job", max: 500 },
  { key: "watches", label: "Logs followed", unit: "log", max: 64 },
];

// A limit as the page shows it: the upload's size in whole GB, the rest as they are.
export const shown = (limits: Limits, key: LimitKey) =>
  (key === "upload_bytes" ? Math.max(1, Math.round(limits.upload_bytes / GB)) : limits[key]);

// What the page's numbers send: only those changed from what is in force, the size in bytes.
export function changeOf(limits: Limits, draft: Partial<Record<LimitKey, number>>): Partial<Limits> {
  const change: Partial<Limits> = {};
  for (const { key } of LIMIT_SPECS) {
    const value = draft[key];
    if (value === undefined || value === shown(limits, key)) continue;
    change[key] = key === "upload_bytes" ? value * GB : value;
  }
  return change;
}

// Whether a change sets any limit higher than it is: then a code is needed.
export const raises = (limits: Limits, change: Partial<Limits>) =>
  (Object.keys(change) as LimitKey[]).some((key) => (change[key] ?? 0) > limits[key]);
