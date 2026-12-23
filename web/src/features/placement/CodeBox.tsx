// The box that asks the owner's 2FA code for what sends more source away from home (part 2 of
// docs/design-system/m27/placement.html): what would happen, the nodes that would get more jobs and
// of which projects, with what those ran last week. The code is sent once and cleared.

import { ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { weekText, type Step, type Week } from "../../lib/placement";
import { Button } from "../../ui/Button";
import { CodeField, Refused, codeReady } from "../remote/CodeField";

interface Props {
  head: string;
  far: Step[];                      // the nodes in other places that would get more jobs
  week: Record<string, Week>;
  busy: boolean;
  problem: string | null;
  send: string;                     // the button's words
  back: string;
  onSend: (code: string) => Promise<void>;
  onBack: () => void;
}

export function CodeBox({ head, far, week, busy, problem, send, back, onSend, onBack }: Props) {
  const [code, setCode] = useState("");
  const box = useRef<HTMLFormElement>(null);
  useEffect(() => { box.current?.querySelector("input")?.focus(); }, []);
  const go = async () => {
    const given = code;
    setCode("");
    await onSend(given);
  };
  return (
    <form ref={box} className="rl-ask" aria-label="Your code for this change" onSubmit={(event) => { event.preventDefault(); if (codeReady(code) && !busy) void go(); }}>
      <p className="flex items-start gap-2 text-sm">
        <ShieldCheck aria-hidden className="mt-hair size-icon flex-none text-ink-2" />
        <span>
          <b className="font-semibold">{head}</b>{" "}
          <span className="text-ink-2">A job that runs in another place sends its project's source code there, through the relay. Home's secrets are never sent.</span>
        </span>
      </p>
      {far.map((step) => (
        <div key={step.node} className="grid gap-1 text-sm">
          <p className="text-ink-2">{step.projects?.length ? <>Projects that would go to <code className="font-mono text-ink-1">{step.node}</code> sooner, and no other:</>
            : <><code className="font-mono text-ink-1">{step.node}</code> may run no project yet, so nothing goes there until you add one.</>}</p>
          {step.projects?.length ? (
            <ul className="ord-goes">
              {step.projects.map((project) => <li key={project}><code>{project}</code> <span className="text-ink-2">{weekText(week[project], step.node)}</span></li>)}
            </ul>
          ) : null}
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <CodeField value={code} onChange={setCode} disabled={busy} />
        <Button type="submit" tone="primary" disabled={!codeReady(code) || busy}>{send}</Button>
        <Button disabled={busy} onClick={onBack}>{back}</Button>
      </div>
      <Refused text={problem} />
    </form>
  );
}
