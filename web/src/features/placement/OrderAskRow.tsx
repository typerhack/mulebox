// An agent's suggested order of nodes, waiting for the owner (part 2 of
// docs/design-system/m27/placement.html): who and why, the order now and as suggested with what
// changes in bold, and the answer. The same under To answer in the notices and at the top of
// Where jobs go. One that sends more source away from home asks the code here.

import { ArrowRight, Bot } from "lucide-react";
import { Fragment, useState } from "react";

import { tokenStore } from "../../lib/api";
import { stamp } from "../../lib/asksText";
import { askKey, changedWaits, orderText, suggests, type AskStep, type OrderAsk } from "../../lib/orderAsks";
import { askerOf } from "../../lib/pauses";
import { WHERE_PART, farInDoubt, systemName, waitText, type Step } from "../../lib/placement";
import { useStore } from "../../lib/store";
import { answerOrder, answeringOrders } from "../../state/orderAnswers";
import { loadPlacement, usePlacement } from "../../state/placementEdits";
import { markRef, openStore } from "../../state/notices";
import { openSettings } from "../../state/settings";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { CodeBox } from "./CodeBox";

const Chain = ({ steps, bold }: { steps: AskStep[]; bold?: Set<string> }) => (
  <span role="img" aria-label={orderText(steps)} className="ord-chain">
    {steps.map((step, at) => (
      <Fragment key={step.node}>
        {at > 0 && <span className="ord-link"><span className={cx("num", bold?.has(step.node) && "font-semibold text-ink-1")}>{waitText(step.wait_s)}</span><ArrowRight aria-hidden className="size-icon-s" /></span>}
        <code className="ord-chip">{step.node}</code>
      </Fragment>
    ))}
  </span>
);

const full = (steps: AskStep[], known: Step[]): Step[] => steps.map((step) => ({ online: true, ...known.find((one) => one.node === step.node), ...step }));

export function OrderAskRow({ ask, inSettings }: { ask: OrderAsk; inSettings?: boolean }) {
  const busy = useStore(answeringOrders).has(askKey(ask)), token = useStore(tokenStore);
  const { body } = usePlacement();
  const [asks, setAsks] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const answer = async (approve: boolean, code = "") => {
    setProblem(null);
    const said = await answerOrder(ask, approve, code);
    if ("problem" in said) setProblem(said.problem);
    else if ("code" in said) { await loadPlacement(); setAsks(true); }
  };
  const known = body?.systems[ask.system]?.steps ?? [];
  const from = [askerOf({ kind: "order", target: "", by: ask.by }), ask.by?.machine && `on ${ask.by.machine}`].filter(Boolean).join(" ");
  const settings = () => {
    openStore.set(false);
    openSettings({ cat: "nodes", part: WHERE_PART }, markRef.current);
  };
  return (
    <NoticeBody head={`${askerOf({ kind: "order", target: "", by: ask.by })} ${suggests(ask)}.`} rest={`"${ask.why}"`}
      who={<>
        <span className="text-sm text-ink-2">{from}{ask.by?.from ? `, for ${ask.by.from}` : ""}. {stamp(ask.at, Date.now() / 1000)}</span>
        <div className="ord-ba">
          <span>Now</span><Chain steps={ask.now} />
          <span>Suggested</span><Chain steps={ask.steps} bold={new Set(changedWaits(ask).map((step) => step.node))} />
        </div>
        <span className="text-sm text-ink-2">Until you answer, jobs go as they do now.{ask.code && " Approving asks your code, as more jobs would leave home."}</span>
      </>}>
      {asks ? (
        <CodeBox head={`More ${systemName(ask.system)} jobs would leave home.`} far={farInDoubt(full(ask.now, known), full(ask.steps, known))} week={body?.week ?? {}}
          busy={busy} problem={problem} send="Approve with the code" back="Not now" onSend={(code) => answer(true, code)}
          onBack={() => { setAsks(false); setProblem(null); }} />
      ) : <>
        <Button disabled={busy || !token} onClick={() => void answer(true)}>Approve</Button>
        <Button tone={inSettings ? undefined : "ghost"} disabled={busy || !token} onClick={() => void answer(false)}>Decline</Button>
        {!inSettings && <Button tone="ghost" aria-haspopup="dialog" onClick={settings}>Open in Settings</Button>}
        {problem && <span role="alert" className="basis-full text-sm font-semibold">Not answered. {problem}</span>}
      </>}
    </NoticeBody>
  );
}

export const orderNotices = (asks: OrderAsk[]): Notice[] => asks.map((ask) => ({
  id: `order:${askKey(ask)}`, group: "answer", level: "warning", Icon: Bot, content: <OrderAskRow ask={ask} />,
}));
