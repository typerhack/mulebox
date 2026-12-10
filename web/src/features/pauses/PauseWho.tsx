// Who paused it, from where, and until when: the same row under every pause (the user's pick,
// option A of docs/design-system/pauses/). A robot for an agent with its session id, or that it
// gave none; a person otherwise; then the dev machine, the folder the command ran from, and
// the time. A missing reason or session is said, never left blank.

import { Bot, Folder, Laptop, Timer, User } from "lucide-react";

import { timeText, type Pause } from "../../lib/pauses";

const PART = "inline-flex min-w-0 items-center gap-1 break-words";

export function PauseWho({ pause }: { pause: Pause }) {
  const by = pause.by ?? {}, agent = by.agent, name = agent || by.person;
  const time = timeText(pause);
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-sm text-ink-2">
      <span className={PART}>
        <span className="sr-only">{agent ? "by the agent" : "by"} </span>
        {agent ? <Bot aria-hidden className="size-icon-s flex-none" /> : <User aria-hidden className="size-icon-s flex-none" />}
        <b className="font-semibold text-ink-1">{name || pause.who || "someone"}</b>
        {by.session ? (
          <code title="Session id" className="rounded-s border border-line bg-surface-1 px-1 text-xs text-ink-1">{by.session.slice(0, 8)}</code>
        ) : agent ? <span>session not known</span> : null}
      </span>
      {by.machine && <span className={PART}><Laptop aria-hidden className="size-icon-s flex-none" />{by.machine}</span>}
      {by.from && <span className={PART}><Folder aria-hidden className="size-icon-s flex-none" />run from {by.from}</span>}
      {/* The times may wrap: a row on a narrow phone is shorter than "since ..., ends by itself at ...". */}
      {time && <span className={`${PART} num whitespace-normal!`}><Timer aria-hidden className="size-icon-s flex-none" />{time}</span>}
    </div>
  );
}

// The reason in the asker's words, quoted; a fact the coordinator wrote, plain.
export function PauseWhy({ pause, quoted }: { pause: Pause; quoted: boolean }) {
  if (!pause.why) return <span className="text-ink-2">No reason given.</span>;
  return quoted ? <q className="text-ink-1">{pause.why}</q> : <span className="text-ink-1">{pause.why}</span>;
}
