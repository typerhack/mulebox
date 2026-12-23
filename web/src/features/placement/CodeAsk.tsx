// The owner's 2FA code for a change that sends more source away from home (part 2 of
// docs/design-system/m27/placement.html), asked where the change is: which nodes would get more
// jobs, and of which projects, with what those ran last week. The code is sent once and cleared.

import { ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { farInDoubt, systemName, weekText } from "../../lib/placement";
import { AGENTS, keepEditing, usePlacement } from "../../state/placementEdits";
import { saveWithCode } from "../../state/settingsSave";
import { Button } from "../../ui/Button";
import { CodeField, Refused, codeReady } from "../remote/CodeField";

export function CodeAsk({ which }: { which: string }) {
  const state = usePlacement();
  const [code, setCode] = useState("");
  const box = useRef<HTMLFormElement>(null);
  useEffect(() => { box.current?.querySelector("input")?.focus(); }, []);
  const { body } = state;
  if (!body) return null;
  const old = body.systems[which]?.steps ?? [], edit = state.orders[which];
  const far = which === AGENTS ? [] : edit?.steps ? farInDoubt(old, edit.steps) : old.filter((step) => step.far);
  const send = async () => {
    const given = code;
    setCode("");
    await saveWithCode(given);
  };
  return (
    <form ref={box} className="rl-ask" aria-label="Your code for this change" onSubmit={(event) => { event.preventDefault(); if (codeReady(code) && !state.busy) void send(); }}>
      <p className="flex items-start gap-2 text-sm">
        <ShieldCheck aria-hidden className="mt-hair size-icon flex-none text-ink-2" />
        <span>
          <b className="font-semibold">{which === AGENTS ? "Agents could send more jobs away from home." : `More ${systemName(which)} jobs would leave home.`}</b>{" "}
          <span className="text-ink-2">A job that runs in another place sends its project's source code there, through the relay. Home's secrets are never sent.</span>
        </span>
      </p>
      {far.map((step) => (
        <div key={step.node} className="grid gap-1 text-sm">
          <p className="text-ink-2">{step.projects?.length ? <>Projects that would go to <code className="font-mono text-ink-1">{step.node}</code> sooner, and no other:</>
            : <><code className="font-mono text-ink-1">{step.node}</code> may run no project yet, so nothing goes there until you add one.</>}</p>
          {step.projects?.length ? (
            <ul className="ord-goes">
              {step.projects.map((project) => <li key={project}><code>{project}</code> <span className="text-ink-2">{weekText(body.week[project], step.node)}</span></li>)}
            </ul>
          ) : null}
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <CodeField value={code} onChange={setCode} disabled={state.busy} />
        <Button type="submit" tone="primary" disabled={!codeReady(code) || state.busy}>Save with the code</Button>
        <Button disabled={state.busy} onClick={keepEditing}>Keep editing</Button>
      </div>
      <Refused text={state.problem} />
    </form>
  );
}
