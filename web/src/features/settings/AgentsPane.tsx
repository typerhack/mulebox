// The Agents category of the Settings window: what agents may do on every node, saved on the
// coordinator with the window's Save (state/agentsEdit.ts). One choice today, whether an agent's
// request for a setting change waits for the owner ("Ask me first", as installed) or is made at
// once and recorded ("Allow, and record it"), with one sentence under it. Read only, controls
// off, when the dashboard's are.

import { useId } from "react";

import type { AgentsOption } from "../../lib/asks";
import { AGENTS_LABEL, AGENTS_SAYS } from "../../lib/asksText";
import { pickAgents, useAgentsPick } from "../../state/agentsEdit";
import { useAsksBody } from "../../state/asks";
import { Segmented } from "../../ui/Segmented";

export const AGENTS_CHOICES = (["ask", "allow"] as AgentsOption[]).map((value) => ({ value, label: AGENTS_LABEL[value] }));
export const AGENTS_QUESTION = "When an agent asks for more space, or another setting change";

export function AgentsPane() {
  const { body, problem } = useAsksBody();
  const picked = useAgentsPick();
  const says = useId(), name = useId();
  const value = picked ?? body?.agents ?? null;
  const editable = body?.editable ?? false;
  if (!body) return <p role="status" className="text-ink-2">{problem ? `Not read. ${problem}` : "Reading"}</p>;
  return (
    <div className="grid gap-2">
      <strong id={name} className="font-semibold">{AGENTS_QUESTION}</strong>
      <Segmented choices={AGENTS_CHOICES} value={value} labelledBy={name} describedBy={says} disabled={!editable}
        onChange={pickAgents} />
      <small id={says} className="max-w-read text-sm text-ink-2">{value ? AGENTS_SAYS[value] : ""}{value === "ask" ? " As installed." : ""}</small>
      {!editable && <p className="text-sm text-ink-2">Read only: this dashboard's controls are off.</p>}
    </div>
  );
}
