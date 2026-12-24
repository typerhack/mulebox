// Why a job the owner named light runs beside the slots, waits for the light place or takes a
// slot after all, in the coordinator's words (coordinator/light_words.py), led by the feather
// (parts 2 and 5 of docs/design-system/m16/light-place.html). What comes before the colon leads.

import { EyeOff, Feather } from "lucide-react";

import type { Job } from "../../lib/types";

export function LightLine({ job }: { job: Job }) {
  const said = job.light;
  if (!said?.text) return null;
  const at = said.text.indexOf(":"), Icon = said.code === "unseen" ? EyeOff : Feather;
  const lead = at > 0 ? said.text.slice(0, at + 1) : "", rest = said.text.slice(at > 0 ? at + 1 : 0);
  return (
    <span className="flex min-w-0 basis-full items-start gap-1 text-sm text-ink-2">
      <Icon aria-hidden className="mt-hair size-icon-s flex-none" />
      <span className="min-w-0 break-words first-letter:uppercase">{lead && <b className="font-semibold text-ink-1">{lead}</b>}{rest}</span>
    </span>
  );
}
