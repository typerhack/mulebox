// A line that may be longer than its box: cut with an ellipsis, the whole text in its tooltip,
// and a small button beside it that copies the whole text (a check for a moment once copied).
// The dashboard is often plain HTTP on a LAN address, where browsers give no clipboard API, so
// the copy falls back to a hidden text field.

import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";

import { Button, IconButton } from "./Button";
import { cx } from "./cx";
import { Tip } from "./Tip";

// Whether `text` reached the clipboard.
export const copyText = (text: string): Promise<boolean> => (navigator.clipboard
  ? navigator.clipboard.writeText(text).then(() => true, () => copyByField(text))
  : Promise.resolve(copyByField(text)));

// Copies `text`, and says so for a moment: a check in the place of the copy icon.
function useCopied(text: string) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(timer);
  }, [copied]);
  return { copied, copy: () => void copyText(text).then(setCopied), Icon: copied ? Check : Copy };
}

export function CopyText({ text, title, className }: { text: string; title?: string; className?: string }) {
  const { copied, copy, Icon } = useCopied(text);
  return (
    <span className={cx("inline-flex min-w-0 max-w-full items-center gap-1", className)}>
      <Tip text={title ? `${title}: ${text}` : text}>
        <span className="min-w-0 truncate">{text}</span>
      </Tip>
      <Tip text={copied ? "Copied" : "Copy"}>
        <button type="button" onClick={copy} aria-label={copied ? "Copied" : `Copy ${title ?? "text"}`}
          className="inline-grid flex-none place-items-center rounded-s p-1 text-ink-3 transition-colors hover:bg-surface-3 hover:text-ink-1">
          <Icon aria-hidden className="size-icon-s" />
        </button>
      </Tip>
    </span>
  );
}

// The button alone, for a row that does not show the text it copies (a folder's path).
export function CopyButton({ text, label }: { text: string; label: string }) {
  const { copied, copy, Icon } = useCopied(text);
  return (
    <IconButton small label={copied ? "Copied" : label} tip={copied ? "Copied" : `${label}: ${text}`} onClick={copy}>
      <Icon aria-hidden className="size-icon-s" />
    </IconButton>
  );
}

function copyByField(text: string): boolean {
  const field = document.createElement("textarea");
  field.value = text;
  field.setAttribute("readonly", "");
  field.style.position = "fixed";
  field.style.opacity = "0";
  document.body.appendChild(field);
  field.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    field.remove();
  }
}

// A button with words, for a command a line names: "Copy the command", then "Copied".
export function CopyWords({ text, children }: { text: string; children: string }) {
  const { copied, copy, Icon } = useCopied(text);
  return <Button title={text} onClick={copy}><Icon aria-hidden className="size-icon-s" />{copied ? "Copied" : children}</Button>;
}
