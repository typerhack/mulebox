// One question before a change of who may do what from away, in place where the change is: what it means, the
// owner's code where it raises exposure, and one button. The code is sent once and cleared after
// every try; the gateway judges, and its refusal is said here in its words.

import { useState, type ReactNode } from "react";

import { Button } from "../../ui/Button";
import { CodeField, Refused, codeReady } from "./CodeField";

interface Props {
  title: string;
  means: ReactNode;
  action: ReactNode;
  keep?: string;             // the button that changes nothing
  code?: boolean;
  danger?: boolean;
  ready?: boolean;           // false while something else of the question is not filled in
  children?: ReactNode;      // such as a field of its own
  go: (code: string) => Promise<string | null>;
  onDone?: () => void;
  onKeep: () => void;
}

export function CodeAsk({ title, means, action, keep = "Not now", code: asks, danger, ready = true, children, go, onDone, onKeep }: Props) {
  const [code, setCode] = useState(""), [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const run = async () => {
    setBusy(true);
    const refused = await go(codeReady(code) ? code : "");
    setBusy(false);
    setCode("");
    setProblem(refused);
    if (!refused) onDone?.();
  };
  return (
    <form className="rl-ask" aria-label={title} onSubmit={(event) => { event.preventDefault(); if (ready && !busy) void run(); }}>
      <p className="text-sm"><b className="font-semibold">{title}</b> <span className="text-ink-2">{means}</span></p>
      {children}
      <div className="flex flex-wrap items-center gap-2">
        {asks && <CodeField value={code} onChange={setCode} disabled={busy} />}
        <Button type="submit" tone={danger ? "danger" : "primary"} disabled={busy || !ready}>{action}</Button>
        <Button disabled={busy} onClick={onKeep}>{keep}</Button>
      </div>
      <Refused text={problem} />
    </form>
  );
}
