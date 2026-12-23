// An agent's pick of a node that waits for the owner, under To answer (M27.11): shown when agents
// must ask first (Settings, Where jobs go). Until it is answered the job goes by the order of nodes.

import { CircleQuestionMark } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { jobHref } from "../../lib/format";
import { useStore } from "../../lib/store";
import { chooserOf, type PickAsk } from "../../lib/where";
import { answerAsk, sendingStore } from "../../state/pickAnswers";
import { Button } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";

function PickAskRow({ ask }: { ask: PickAsk }) {
  const sending = useStore(sendingStore), token = useStore(tokenStore);
  const off = sending.has(ask.key) || !token;
  const [problem, setProblem] = useState<string | null>(null);
  const { pick, jobs } = ask;
  const answer = async (approve: boolean) => setProblem(await answerAsk(ask, approve));
  return (
    <NoticeBody head={`${chooserOf(pick)} wants ${pick.node} for ${ask.name}.`}
      rest={<>{pick.why && `"${pick.why}". `}{pick.only ? `Approved, it runs only there.` : `Approved, it goes there first, and by the order of nodes if ${pick.node} cannot start it in time.`} Until you answer, it goes by the order. <a href={jobHref(jobs[0])} className="font-medium text-ink-1 underline">Open the job</a></>}>
      <Button disabled={off} onClick={() => void answer(true)}>Approve {pick.node}</Button>
      <Button tone="ghost" disabled={off} onClick={() => void answer(false)}>Decline</Button>
      {problem && <span role="alert" className="basis-full text-sm font-semibold">Not answered. {problem}</span>}
    </NoticeBody>
  );
}

export const pickNotices = (asks: PickAsk[]): Notice[] => asks.map((ask) => ({
  id: `pick:${ask.key}`, group: "answer", level: "warning", Icon: CircleQuestionMark, content: <PickAskRow ask={ask} />,
}));
