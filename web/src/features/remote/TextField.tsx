// A labelled line of text on the Remote access page. A `secret` is hidden as it is typed, and no
// password manager is offered it.

import { useId } from "react";

import { WithCode } from "../../ui/Code";

interface Props { label: string; value: string; onChange: (next: string) => void; hint: string; secret?: boolean }

export function TextField({ label, value, onChange, hint, secret }: Props) {
  const id = useId();
  return (
    <div className="pw-field">
      <label htmlFor={id}>{label}</label>
      <span className="pw-box">
        <input id={id} type={secret ? "password" : "text"} autoComplete="off" autoCapitalize="none" spellCheck={false} data-1p-ignore data-lpignore="true"
          aria-describedby={`${id}-h`} value={value} onChange={(event) => onChange(event.target.value)} />
      </span>
      <p id={`${id}-h`} className="text-sm text-ink-2"><WithCode text={hint} /></p>
    </div>
  );
}
