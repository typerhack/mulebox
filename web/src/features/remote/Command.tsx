// A command to type, set in mono, cut with an ellipsis when long (the whole in its tooltip), with
// a button that copies it.

import { CopyButton } from "../../ui/Copy";
import { Tip } from "../../ui/Tip";

export function Command({ text }: { text: string }) {
  return (
    <span className="flex min-w-0 items-center gap-1">
      <Tip text={text}>
        <code className="min-w-0 truncate rounded-s border border-line bg-surface-1 px-1 font-mono text-sm text-ink-1">{text}</code>
      </Tip>
      <CopyButton text={text} label="Copy the command" />
    </span>
  );
}
