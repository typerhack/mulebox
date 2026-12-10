// Resume on a pause's notice, asked twice (option A of docs/design-system/pauses/): the first
// press puts "Keep paused" where the pointer is and says whose pause it ends; the second, the
// accent button, sends it. Resuming restarts work and destroys nothing, so it is not the danger
// one. A machine and a job resume through their control routes, a hold is released; a paused
// project has no route here, so its line gives the command to copy. With the controls off every
// line gives its command.

import { Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { controlJob, controlMachine, problemText, releaseHold, resumeProject, tokenStore } from "../../lib/api";
import { askText, doneText, liftOf, type Pause } from "../../lib/pauses";
import { useStore } from "../../lib/store";
import { say } from "../../state/notices";
import { Button } from "../../ui/Button";
import { CopyButton } from "../../ui/Copy";

type Step = "idle" | "asking" | "sending" | "done";

function send(pause: Pause, action: "machine" | "job" | "hold" | "project") {
  if (action === "project") return resumeProject(pause.target);
  if (action === "machine") return controlMachine(pause.target, "resume");
  if (action === "job") return controlJob(pause.target, "resume");
  return releaseHold(pause.job_id ?? pause.target);
}

function Command({ command }: { command: string }) {
  return (
    <span className="inline-flex min-w-0 flex-wrap items-center gap-2 text-sm text-ink-2">
      <span>From a dev machine:</span>
      <code className="rounded-s border border-line bg-surface-1 px-1 text-xs text-ink-1 break-all">{command}</code>
      <CopyButton text={command} label="Copy the command" />
    </span>
  );
}

export function PauseLift({ pause, title }: { pause: Pause; title: string }) {
  const token = useStore(tokenStore);
  const [step, setStep] = useState<Step>("idle");
  const [problem, setProblem] = useState<string | null>(null);
  const keep = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (step === "asking") keep.current?.focus(); }, [step]);
  const lift = liftOf(pause);
  if (!lift) return null;
  if (!lift.action || !token) return lift.command ? <Command command={lift.command} /> : null;
  const action = lift.action;
  const go = async () => {
    setStep("sending");
    setProblem(null);
    try {
      await send(pause, action);
      setStep("done");
      say({ head: doneText(pause) });  // the pause's notice goes with the pause
    } catch (failure) {
      setStep("idle");
      setProblem(`Not ${lift.word === "Release" ? "released" : "resumed"}. ${problemText(failure)}`);
    }
  };
  if (step === "done") return <output role="status" className="text-sm text-ink-2">{doneText(pause)}</output>;
  if (step === "idle") {
    return (
      <span className="inline-flex flex-wrap items-center gap-2">
        {problem && <span role="alert" className="text-sm font-medium">{problem}</span>}
        <Button aria-label={`${lift.word} ${pause.target}`} onClick={() => setStep("asking")}>
          <Play aria-hidden className="size-icon-s" />{lift.word}
        </Button>
      </span>
    );
  }
  return (
    <span className="flex basis-full flex-wrap items-center gap-2">
      <p className="max-w-read basis-full text-sm">{askText(pause, title)}</p>
      <Button ref={keep} disabled={step === "sending"} onClick={() => setStep("idle")}>{lift.keep}</Button>
      <Button tone="primary" disabled={step === "sending"} onClick={() => void go()}>
        <Play aria-hidden className="size-icon-s" />{lift.go}
      </Button>
    </span>
  );
}
