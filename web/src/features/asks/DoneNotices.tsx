// "Done lately" among the notices: nothing is wrong and nothing waits. What the owner just
// answered, with Undo until the node has taken it; each change applied without asking in the
// last day, "as you allowed", with Undo and Got it, which hides it in this browser; and what
// this page did that no API keeps (state/notices.ts, `doneStore`). The mark counts none of it.

import { Ban, Bot, CircleCheck } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import type { Change } from "../../lib/asks";
import { allowedLine, valueText } from "../../lib/asksText";
import { useStore } from "../../lib/store";
import { dropDecided, gotIt, undo, undoneStore, type Decided } from "../../state/asks";
import { tickStore } from "../../state/live";
import { dropDone, type Said } from "../../state/notices";
import { Button, LinkButton } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { UndoButton } from "./UndoButton";

// Undo, and what went wrong when it did not take.
function useUndo() {
  const editable = useStore(tokenStore) !== null;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const run = async (act: () => Promise<string | null>) => { setBusy(true); setProblem(await act()); setBusy(false); };
  const alert = problem && <span role="alert" className="basis-full text-sm font-semibold">Not undone. {problem}</span>;
  return { off: busy || !editable, run, alert };
}

function DecidedBody({ decided }: { decided: Decided }) {
  const { off, run, alert } = useUndo();
  return (
    <NoticeBody head={decided.line.head} rest={decided.line.rest}>
      {decided.approve ? decided.change && <UndoButton disabled={off} onUndo={() => void run(() => undo(decided.change))} />
        : <Button tone="ghost" onClick={() => dropDecided(decided.change)}>Got it</Button>}
      {alert}
    </NoticeBody>
  );
}

function AllowedBody({ change }: { change: Change }) {
  const back = useStore(undoneStore).has(change.id);
  const { off, run, alert } = useUndo();
  useStore(tickStore);
  const line = back ? { head: `Undone: ${change.node} is back to ${valueText(change.setting, change.old)}.`, rest: "The node takes it with its next check-in." }
    : allowedLine(change, Date.now() / 1000);
  return (
    <NoticeBody head={line.head} rest={line.rest}>
      {!back && change.undoable && <UndoButton tone="secondary" disabled={off} onUndo={() => void run(() => undo(change.id))} />}
      <Button tone="ghost" onClick={() => gotIt(change.id)}>Got it</Button>
      {alert}
    </NoticeBody>
  );
}

function SaidBody({ said }: { said: Said }) {
  const { off, run, alert } = useUndo();
  const undoIt = said.undo;
  return (
    <NoticeBody head={said.head} rest={said.rest}>
      {undoIt && <UndoButton tone="secondary" disabled={off} onUndo={() => void run(async () => {
        const problem = await undoIt();
        if (!problem) dropDone(said.id);
        return problem;
      })} />}
      {said.link && <LinkButton href={said.link.href}>{said.link.text}</LinkButton>}
      <Button tone="ghost" onClick={() => dropDone(said.id)}>Got it</Button>
      {alert}
    </NoticeBody>
  );
}

const DONE = { group: "done", level: "calm" } as const;

export function doneNotices(decided: Decided[], allowed: Change[], said: Said[]): Notice[] {
  return [
    ...decided.map((d): Notice => ({ ...DONE, id: `decided:${d.change || d.asks.join()}`, Icon: d.approve ? CircleCheck : Ban,
      tone: d.approve ? "text-passed" : "text-cancelled", content: <DecidedBody decided={d} /> })),
    ...said.map((s): Notice => ({ ...DONE, id: s.id, Icon: CircleCheck, tone: "text-passed", content: <SaidBody said={s} /> })),
    ...allowed.map((change): Notice => ({ ...DONE, id: `allowed:${change.id}`, Icon: Bot, content: <AllowedBody change={change} /> })),
  ];
}
