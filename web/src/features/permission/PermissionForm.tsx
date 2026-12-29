// The one question, wherever it is asked (docs/design-system/m36/permission.html): who asked, the question,
// what a yes means, the owner's code and two buttons. The same form is a page of its own, opened by the
// link an agent gives (AskPage.tsx), and a row under "To answer" in the notices.

import { Bot, CircleAlert, CircleCheck, Clock, TriangleAlert } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { tokenStore } from "../../lib/api";
import { away } from "../../lib/away";
import { asked, doneRest, meansOf, questionOf, standing, type PermissionAsk } from "../../lib/permission";
import { useStore } from "../../lib/store";
import { tickStore } from "../../state/live";
import { answerPermission } from "../../state/permission";
import { Button, LinkButton } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { cx } from "../../ui/cx";
import { CODE_DIGITS, codeReady } from "../remote/CodeField";

type Look = "good" | "warn" | "plain";
const LOOKS = { good: { Icon: CircleCheck, tone: "text-passed" }, warn: { Icon: TriangleAlert, tone: "text-warning" }, plain: { Icon: Clock, tone: "text-ink-2" } };
export function NoteLine({ look, head, children }: { look: Look; head: string; children: ReactNode }) {
  const { Icon, tone } = LOOKS[look];
  return (
    <p className={cx("pa-note", look)}>
      <Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", tone)} />
      <span><b className="font-semibold">{head}</b> {children}</span>
    </p>
  );
}

function Code({ value, onChange, problem, disabled }: { value: string; onChange: (next: string) => void; problem: string | null; disabled: boolean }) {
  const id = useId();
  return (
    <div className="grid justify-items-start gap-1">
      <label htmlFor={id} className="text-sm font-medium">Code from your authenticator app</label>
      <input id={id} className={cx("rl-code num", problem && "bad")} type="text" inputMode="numeric" autoComplete="one-time-code"
        maxLength={CODE_DIGITS} placeholder="000000" value={value} disabled={disabled}
        aria-invalid={problem ? true : undefined} aria-describedby={problem ? `${id}-e` : undefined}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, CODE_DIGITS))} />
      {problem && (
        <p id={`${id}-e`} role="alert" className="flex items-start gap-1 text-sm text-danger">
          <CircleAlert aria-hidden className="mt-hair size-icon-s flex-none" />
          <span>Nothing was allowed: <WithCode text={problem} codeClassName="font-mono text-ink-1" /></span>
        </p>
      )}
    </div>
  );
}

interface Props {
  ask: PermissionAsk;
  small?: boolean;                                 // in the notices
  onAnswer?: (now: PermissionAsk) => void;         // told once, after a yes or a no given here
}

export function PermissionForm({ ask: said, small, onAnswer }: Props) {
  const [code, setCode] = useState(""), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const [here, setHere] = useState<{ ask: PermissionAsk; waited: boolean; yes: boolean } | null>(null);
  const result = useRef<HTMLDivElement>(null);
  useStore(tickStore);
  const at = away(), token = useStore(tokenStore), can = Boolean(at ?? token), node = at?.node ?? "the node";
  const ask = here?.ask ?? said, now = Date.now() / 1000, Head = small ? "h5" : "h1";
  useEffect(() => { if (here) result.current?.focus(); }, [here]);

  const answer = async (yes: boolean) => {
    setBusy(true);
    const reply = await answerPermission(ask.id, yes ? "allow" : "not_now", yes ? code : undefined);
    setBusy(false);
    setCode("");
    if (typeof reply === "string") { setProblem(reply); return; }
    setProblem(null);
    setHere({ ask: reply, waited: ask.job_waits, yes: yes && reply.state === "allowed" });
    onAnswer?.({ ...reply, job_waits: ask.job_waits });
  };

  const top = (
    <>
      <p className="flex items-start gap-2 text-sm text-ink-2">
        <Bot aria-hidden className="mt-hair size-icon-s flex-none" />
        <span>An agent on <b className="font-semibold text-ink-1">{ask.device}</b> asked {asked(ask.last_asked, now)}.
          {at && !small && " You opened this from away, through the relay."}</span>
      </p>
      <Head className="pa-q">{questionOf(ask)}</Head>
    </>
  );
  if (ask.state !== "waiting") {
    const how = here?.yes ? { good: true, head: "Allowed.", rest: doneRest(here.waited) } : standing(ask, now);
    return (
      <div className={cx("pa", small && "small")}>
        {top}
        <div ref={result} tabIndex={-1} role="status" className="outline-none">
          <NoteLine look={how.good ? "good" : "plain"} head={how.head}>{how.rest}</NoteLine>
        </div>
        {here?.yes && <p className="text-sm text-ink-2">{at ? "The dashboard at home shows a notice of this, with Take back." : `To take it back: Remote access, Devices, ${ask.device}.`} Taking back asks no code.</p>}
        <div className="pa-acts">
          <LinkButton tone={here?.yes ? "primary" : "secondary"} href="#/">Open the dashboard</LinkButton>
          {!here?.yes && <LinkButton tone="ghost" href="#/remote">Remote access</LinkButton>}
        </div>
      </div>
    );
  }
  return (
    <form className={cx("pa", small && "small")} aria-label={questionOf(ask)}
      onSubmit={(event) => { event.preventDefault(); if (codeReady(code) && !busy) void answer(true); }}>
      {top}
      {ask.known === false && (
        <NoteLine look="warn" head="A name new to this node.">No job of a project called {ask.about} ever ran here. Check the name before you allow it.</NoteLine>)}
      {!ask.job_waits && (
        <NoteLine look="plain" head="No job waits for this now.">You can still allow it. Then tell your agent to send the job again.</NoteLine>)}
      <p className={cx("text-ink-2", small && "text-sm")}>{meansOf(ask.kind, node)}</p>
      <Code value={code} onChange={setCode} problem={problem} disabled={busy || !can} />
      <div className="pa-acts">
        <Button type="submit" tone="primary" disabled={busy || !can || !codeReady(code)}>{ask.job_waits ? "Allow" : "Allow for next time"}</Button>
        <Button tone="ghost" disabled={busy || !can} onClick={() => void answer(false)}>Not now</Button>
      </div>
      <p className="text-sm text-ink-2">
        {can ? <>Only this project and only this dev machine. Your agent never sees the code. After Not now, {ask.device} is refused without asking again for 7 days.</>
          : "This dashboard's controls are off, so it cannot be answered here."}
      </p>
    </form>
  );
}
