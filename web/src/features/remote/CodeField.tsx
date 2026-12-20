// The six-digit code from the owner's authenticator app, asked where a change raises exposure on
// the Remote access page (M27.10 part 2). Only digits are taken; the code lives in the field's
// own state until it is sent once, and the caller clears it after every try. `Refused` says the
// gateway's answer in its words, where the action was.

import { CircleAlert } from "lucide-react";
import { useId } from "react";

import { WithCode } from "../../ui/Code";

export const CODE_DIGITS = 6;
export const codeReady = (code: string) => new RegExp(`^\\d{${CODE_DIGITS}}$`).test(code);

export function CodeField({ value, onChange, disabled }: { value: string; onChange: (next: string) => void; disabled?: boolean }) {
  const id = useId();
  return (
    <span className="inline-flex items-center gap-2">
      <label htmlFor={id} className="text-sm text-ink-2">Code</label>
      <input id={id} className="rl-code num" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={CODE_DIGITS}
        placeholder="000000" aria-label="Six digit code from your authenticator app" value={value} disabled={disabled}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, CODE_DIGITS))} />
    </span>
  );
}

export const Refused = ({ text }: { text: string | null }) => (text ? (
  <p role="alert" className="flex items-start gap-1 text-sm text-danger">
    <CircleAlert aria-hidden className="mt-hair size-icon-s flex-none" /><span><WithCode text={text} codeClassName="font-mono text-ink-1" /></span>
  </p>
) : null);
