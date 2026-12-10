// Agents' requests among the notices, under "To answer" until answered (the user's pick, option
// A of docs/design-system/approvals/): up to two requests are a notice each, answered where they
// are or opened in the review window; from three, one notice with the count per node and the
// oldest age, and Review all. Requests for one setting of one node get one answer.

import { CircleQuestionMark } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { roomOf, type AskGroup } from "../../lib/asks";
import { askLine, foldLine, valueText } from "../../lib/asksText";
import { useStore } from "../../lib/store";
import { answer, answeringStore, groupKey, reviewStore, settlingStore } from "../../state/asks";
import { tickStore } from "../../state/live";
import { markRef, openStore } from "../../state/notices";
import { useStorage } from "../../state/storage";
import { Button } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";

export const FOLD_FROM = 3;

// The window opens over the page; the panel closes under it, and the mark gets the focus back.
function review(groups: AskGroup[]) {
  reviewStore.set({ groups, opener: markRef.current });
  openStore.set(false);
}

function AskOne({ group }: { group: AskGroup }) {
  const { body } = useStorage();
  const editable = useStore(tokenStore) !== null, settling = useStore(settlingStore);
  useStore(tickStore);
  const busy = useStore(answeringStore).has(groupKey(group));
  const [problem, setProblem] = useState<string | null>(null);
  const off = busy || !editable || settling;
  const room = roomOf(body, group.node), line = askLine(group, room, Date.now() / 1000);
  const quick = async (approve: boolean) => setProblem(await answer(group, approve, room?.limit ?? null));
  return (
    <NoticeBody head={line.head} rest={line.rest}>
      <Button disabled={off} onClick={() => void quick(true)}>Approve {valueText(group.setting, group.largest)}</Button>
      <Button aria-haspopup="dialog" onClick={() => review([group])}>Review</Button>
      <Button tone="ghost" disabled={off} onClick={() => void quick(false)}>Decline</Button>
      {problem && <span role="alert" className="basis-full text-sm font-semibold">Not answered. {problem}</span>}
    </NoticeBody>
  );
}

function AskFold({ groups, count }: { groups: AskGroup[]; count: number }) {
  useStore(tickStore);
  const line = foldLine(groups, Date.now() / 1000);
  return (
    <NoticeBody head={line.head} rest={line.rest}>
      <Button aria-haspopup="dialog" onClick={() => review(groups)}>Review all {count}</Button>
    </NoticeBody>
  );
}

const ICON = { Icon: CircleQuestionMark, group: "answer", level: "warning" } as const;

export function askNotices(groups: AskGroup[]): Notice[] {
  const count = groups.reduce((n, group) => n + group.asks.length, 0);
  if (count >= FOLD_FROM) return [{ ...ICON, id: "asks", count, content: <AskFold groups={groups} count={count} /> }];
  return groups.map((group) => ({ ...ICON, id: `ask:${groupKey(group)}`, count: group.asks.length, content: <AskOne group={group} /> }));
}
