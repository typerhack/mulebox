// The fields of the password's forms: a password with an eye that shows what was typed, the
// six-digit code under its own words, "Prove it is you with" (the current password or a code),
// and what stands in their way while no try is taken. Each has a real label and the autocomplete
// a password manager looks for.

import { CircleAlert, Eye, EyeOff, OctagonAlert } from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";

import { PASSWORD_COMMAND, waitText } from "../../lib/password";
import { cx } from "../../ui/cx";
import { Segmented } from "../../ui/Segmented";
import { CODE_DIGITS } from "../remote/CodeField";

export function Under({ id, error, hint }: { id: string; error?: string | null; hint?: string }) {
  if (error) return <p id={id} role="alert" className="flex items-start gap-1 text-sm font-medium"><CircleAlert aria-hidden className="mt-hair size-icon-s flex-none text-danger" /><span>{error}</span></p>;
  return hint ? <p id={id} className="text-sm text-ink-2">{hint}</p> : null;
}

interface FieldProps { label: string; value: string; onChange: (next: string) => void; error?: string | null; hint?: string; disabled?: boolean }

export function PasswordField({ label, value, onChange, error, hint, disabled, current }: FieldProps & { current?: boolean }) {
  const id = useId(), [shown, setShown] = useState(false);
  return (
    <div className="pw-field">
      <label htmlFor={id}>{label}</label>
      <span className={cx("pw-box", error && "bad")}>
        <input id={id} type={shown ? "text" : "password"} autoComplete={current ? "current-password" : "new-password"} value={value} disabled={disabled}
          spellCheck={false} autoCapitalize="none" aria-invalid={Boolean(error)} aria-describedby={error || hint ? `${id}-d` : undefined} onChange={(event) => onChange(event.target.value)} />
        <button type="button" aria-label={`Show ${label.toLowerCase()}`} aria-pressed={shown} disabled={disabled} onClick={() => setShown(!shown)}>
          {shown ? <EyeOff aria-hidden className="size-icon-s" /> : <Eye aria-hidden className="size-icon-s" />}
        </button>
      </span>
      <Under id={`${id}-d`} error={error} hint={hint} />
    </div>
  );
}

export function CodeInput({ value, onChange, error, hint, disabled }: Omit<FieldProps, "label">) {
  const id = useId();
  return (
    <div className="pw-field">
      <label htmlFor={id}>Code from your authenticator app</label>
      <input id={id} className="rl-code num" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={CODE_DIGITS} placeholder="000000"
        value={value} disabled={disabled} aria-invalid={Boolean(error)} aria-describedby={error || hint ? `${id}-d` : undefined}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, CODE_DIGITS))} />
      <Under id={`${id}-d`} error={error} hint={hint} />
    </div>
  );
}

export type By = "password" | "code";
interface ProveProps { by: By; onBy: (by: By) => void; value: string; onChange: (next: string) => void; error?: string | null; disabled?: boolean; codes: boolean }

// With no 2FA on the node only the current password counts, so no choice is shown.
export function Prove({ by, onBy, value, onChange, error, disabled, codes }: ProveProps) {
  const id = useId();
  return (
    <>
      {codes && (
        <div className="pw-field pw-prove">
          <span id={id} className="text-sm font-medium">Prove it is you with</span>
          <Segmented small labelledBy={id} disabled={disabled} value={by} onChange={onBy}
            choices={[{ value: "password", label: "The current password" }, { value: "code", label: "A code from your app" }]} />
        </div>
      )}
      {by === "password" ? <PasswordField current label="Current password" value={value} onChange={onChange} error={error} disabled={disabled} />
        : <CodeInput value={value} onChange={onChange} error={error} disabled={disabled} />}
    </>
  );
}

// Seconds left until a try is taken again, counting down.
export function useWait(): [number, (s: number) => void] {
  const [until, setUntil] = useState(0), [left, setLeft] = useState(0);
  useEffect(() => {
    if (!until) return undefined;
    const tick = () => {
      const now = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      setLeft(now);
      if (!now) setUntil(0);
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [until]);
  return [left, (s) => { setLeft(s); setUntil(s ? Date.now() + s * 1000 : 0); }];
}

export const Note = ({ tone, icon, children }: { tone?: "warn" | "stop" | "box"; icon: ReactNode; children: ReactNode }) => (
  <div className={cx("pw-note", tone)}>{icon}<div>{children}</div></div>
);

export const Wait = ({ left }: { left: number }) => (left ? (
  <div role="alert">
    <Note tone="stop" icon={<OctagonAlert aria-hidden className="size-icon-s text-danger" />}>
      <b className="font-semibold">Too many wrong tries. Try again in <span aria-hidden className="num">{waitText(left)}</span><span className="sr-only">a while</span>.</b>{" "}
      The wait grows with each wrong try, up to 15 minutes. <code>{PASSWORD_COMMAND}</code> on the node sets a new one with no wait.
    </Note>
  </div>
) : null);
