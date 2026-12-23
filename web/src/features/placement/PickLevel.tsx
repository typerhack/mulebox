// What an agent's own pick of a node does (option A of docs/design-system/m27/placement.html):
// allowed with a reason, asked of the owner first, or never, and the nodes no agent picks.

import { Bot } from "lucide-react";
import { useId } from "react";

import { LEVELS, LEVEL_SAYS, type AgentPicks } from "../../lib/placement";
import { Segmented } from "../../ui/Segmented";

export const PICK_QUESTION = "When an agent picks a node for its own job";

export function PickLevel({ value, nodes, can, onChange }: { value: AgentPicks; nodes: string[]; can: boolean; onChange: (next: AgentPicks) => void }) {
  const name = useId(), says = useId(), never = useId();
  const flip = (node: string) =>
    onChange({ ...value, never: value.never.includes(node) ? value.never.filter((one) => one !== node) : [...value.never, node] });
  return (
    <section className="grid gap-2" aria-labelledby={name}>
      <h4 id={name} className="flex items-center gap-2 font-semibold"><Bot aria-hidden className="size-icon text-ink-2" />{PICK_QUESTION}</h4>
      <Segmented choices={LEVELS} value={value.level} labelledBy={name} describedBy={says} disabled={!can}
        onChange={(level) => onChange({ ...value, level })} />
      <p id={says} className="max-w-read text-sm text-ink-2">{LEVEL_SAYS[value.level]}</p>
      {value.level !== "never" && (
        <div role="group" aria-labelledby={never} className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <span id={never} className="text-ink-2">Agents never pick</span>
          {nodes.map((node) => (
            <label key={node} className="inline-flex min-h-ctl-s items-center gap-2 touch:min-h-ctl-touch">
              <input type="checkbox" className="ord-tick" checked={value.never.includes(node)} disabled={!can} onChange={() => flip(node)} />
              <code className="font-mono">{node}</code>
            </label>
          ))}
        </div>
      )}
    </section>
  );
}
