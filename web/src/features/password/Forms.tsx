// The password's three forms and one confirmation, each opened in its place on the pane and sent
// by its own button: set the first one (a code), change it, remove it (the current password or a
// code), and sign every other browser out. A refused proof is emptied; the new password stays.

import { Bot, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { others, wrongNew, type PasswordAsk, type PasswordBody, type Proof, type Refusal } from "../../lib/password";
import { when } from "../../lib/asksText";
import { changePassword, formStore, removePassword, setPassword, signOutOthers } from "../../state/password";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { codeReady } from "../remote/CodeField";
import { CodeInput, Note, PasswordField, Prove, Under, Wait, useWait, type By } from "./Fields";

const close = () => formStore.set(null);

interface ShapeProps { title: ReactNode; label: string; go: string; stay?: string; tone?: "primary" | "danger" | "secondary"; busy: boolean; off?: boolean;
                       after?: ReactNode; danger?: boolean; onSend: () => void; children?: ReactNode }

function Shape({ title, label, go, stay = "Cancel", tone = "primary", busy, off, after, danger, onSend, children }: ShapeProps) {
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => { (form.current?.querySelector<HTMLElement>("input") ?? form.current?.querySelector<HTMLElement>("button"))?.focus(); }, []);
  const send = (event: FormEvent) => { event.preventDefault(); if (!busy && !off) onSend(); };
  return (
    <form ref={form} noValidate aria-label={label} className={cx("pw-form", danger && "danger")} onSubmit={send}>
      <h4 className="flex items-center gap-2 text-base font-semibold">{title}</h4>
      {children}
      <div className="pw-ends flex flex-wrap gap-2">
        <Button type="submit" tone={tone} disabled={busy || off}>{busy ? "Working" : go}</Button>
        <Button tone="ghost" disabled={busy} onClick={close}>{stay}</Button>
      </div>
      {after && <p className="text-sm text-ink-2">{after}</p>}
    </form>
  );
}

const AskLine = ({ ask }: { ask: PasswordAsk }) => (
  <Note tone="box" icon={<Bot aria-hidden className="size-icon-s" />}>
    <b className="font-semibold">Asked by {ask.who}</b>,{" "}
    <span className="text-ink-2">{when(ask.asked_at, Date.now() / 1000)}: "{ask.reason}". You type the password here. The agent never sees it; it is only told whether one was set.</span>
  </Note>
);

// One send at a time, and what came back: a wait counts down, anything else is said under the proof.
function useSend() {
  const [busy, setBusy] = useState(false), [refused, setRefused] = useState<Refusal | null>(null), [left, setLeft] = useWait();
  const send = async (run: () => Promise<Refusal | null>, onRefused?: (said: Refusal) => void) => {
    setBusy(true);
    setRefused(null);
    const said = await run();
    if (!said) return;            // done: the form is gone
    setBusy(false);
    setRefused(said);
    setLeft(said.wait_s);
    onRefused?.(said);
  };
  return { busy, refused: refused?.error === "dashboard.password_wait" ? null : refused?.message ?? null, left, send, clear: () => setRefused(null) };
}

function useNew(min?: number) {
  const [first, setFirst] = useState(""), [again, setAgain] = useState(""), [tried, setTried] = useState(false);
  const wrong = wrongNew(first, again, min), ok = !wrong.first && !wrong.again;
  const fields = (hint: string) => (
    <>
      <PasswordField label="New password" value={first} onChange={setFirst} error={tried ? wrong.first : null} hint={hint} />
      <PasswordField label="New password, again" value={again} onChange={setAgain} error={tried ? wrong.again : null} />
    </>
  );
  return { first, ok, check: () => { setTried(true); return ok; }, fields };
}

export function SetForm({ body, ask }: { body: PasswordBody; ask?: PasswordAsk }) {
  const typed = useNew(body.min), { busy, refused, left, send, clear } = useSend();
  const [code, setCode] = useState(""), [missing, setMissing] = useState(false);
  const go = () => {
    const ready = codeReady(code);
    setMissing(!ready);
    if (typed.check() && ready) void send(() => setPassword(typed.first, code, ask), () => setCode(""));
  };
  return (
    <Shape title="Set a password" label="Set a password" go="Set password" busy={busy} off={left > 0} onSend={go}
      after={body.tls === undefined ? null : "This browser stays signed in. Every other device is asked for the password on its next click."}>
      {ask && <AskLine ask={ask} />}
      {typed.fields(`At least ${body.min ?? 10} characters. There are no user names: everyone you let in types this one.`)}
      <CodeInput value={code} disabled={left > 0} onChange={(next) => { setCode(next); setMissing(false); clear(); }}
        error={refused ?? (missing ? "Type the six digits your app shows." : null)}
        hint="Six digits, from the mulebox entry in the app on your phone: the code you use for remote access. It proves you are the owner, so nobody else on your network can set a password and lock you out." />
      <Wait left={left} />
    </Shape>
  );
}

function useProof(codes: boolean, clear: () => void) {
  const [by, setBy] = useState<By>("password"), [value, setValue] = useState(""), [missing, setMissing] = useState(false);
  const ready = by === "code" ? codeReady(value) : Boolean(value);
  const proof: Proof = by === "code" ? { code: value } : { current: value };
  const change = (next: string) => { setValue(next); setMissing(false); clear(); };
  return {
    proof, empty: () => setValue(""), check: () => { setMissing(!ready); return ready; },
    field: (refused: string | null, off: boolean) => (
      <Prove codes={codes} by={by} value={value} disabled={off} onChange={change} onBy={(next) => { setBy(next); change(""); }}
        error={refused ?? (missing ? by === "code" ? "Type the six digits your app shows." : "Type the password in use now." : null)} />
    ),
  };
}

export function ChangeForm({ body, ask }: { body: PasswordBody; ask?: PasswordAsk }) {
  const typed = useNew(body.min), { busy, refused, left, send, clear } = useSend();
  const proof = useProof(Boolean(body.code), clear);
  const go = () => {
    const ready = proof.check();
    if (typed.check() && ready) void send(() => changePassword(typed.first, proof.proof, ask), proof.empty);
  };
  const out = body.others ?? 0;
  return (
    <Shape title="Change the password" label="Change the password" go="Change password" busy={busy} off={left > 0} onSend={go}
      after={`This browser stays signed in.${out ? ` The ${others(out)} ${out === 1 ? "is" : "are"} signed out and need${out === 1 ? "s" : ""} the new password.` : ""}`}>
      {ask && <AskLine ask={ask} />}
      {proof.field(refused, left > 0)}
      {typed.fields(`At least ${body.min ?? 10} characters.`)}
      <Wait left={left} />
    </Shape>
  );
}

export function RemoveForm({ body }: { body: PasswordBody }) {
  const { busy, refused, left, send, clear } = useSend();
  const proof = useProof(Boolean(body.code), clear);
  return (
    <Shape danger title={<><TriangleAlert aria-hidden className="size-icon text-danger" />Remove the password?</>} label="Remove the password" go="Remove password" stay="Keep the password"
      tone="danger" busy={busy} off={left > 0} after="Applies at once. The SSH tunnel works as before."
      onSend={() => { if (proof.check()) void send(() => removePassword(proof.proof), proof.empty); }}>
      <p className="max-w-read">After this, any device on your network ({body.range}) opens the dashboard with no sign-in. It can read every job's log and cancel, pause, boost or reorder jobs.</p>
      {proof.field(refused, left > 0)}
      <Wait left={left} />
    </Shape>
  );
}

export function SignOutForm({ body }: { body: PasswordBody }) {
  const { busy, refused, send } = useSend(), out = body.others ?? 0;
  return (
    <Shape title={`Sign out the ${others(out)}?`} label="Sign out everywhere" go={`Sign out ${others(out)}`} tone="secondary" busy={busy} onSend={() => void send(signOutOthers)}>
      <p className="max-w-read">Each of them is asked for the password on its next click. This browser stays signed in, and the password stays the same. To keep someone out who knows it, change the password instead.</p>
      <Under id="pw-out" error={refused} />
    </Shape>
  );
}
