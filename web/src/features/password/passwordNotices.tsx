// An agent's ask for a dashboard password, under "To answer" in the notices: who and why, and the
// form one click away. The owner types the password there; the agent never sees it.

import { Bot } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { when } from "../../lib/asksText";
import type { PasswordAsk } from "../../lib/password";
import { useStore } from "../../lib/store";
import { notNow, openPassword } from "../../state/password";
import { Button } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";

function AskRow({ ask }: { ask: PasswordAsk }) {
  const token = useStore(tokenStore), [problem, setProblem] = useState<string | null>(null);
  return (
    <NoticeBody head="An agent asks you to set a dashboard password." rest={`"${ask.reason}"`}
      who={<span className="text-sm text-ink-2">Asked by {ask.who}, {when(ask.asked_at, Date.now() / 1000)}. You type it yourself; the agent never sees it.</span>}>
      <Button aria-haspopup="dialog" onClick={() => openPassword(ask)}>Set a password</Button>
      <Button tone="ghost" disabled={!token} onClick={() => void notNow(ask).then(setProblem)}>Not now</Button>
      {problem && <span role="alert" className="basis-full text-sm font-semibold">Not answered. {problem}</span>}
    </NoticeBody>
  );
}

export const passwordNotices = (ask: PasswordAsk | null): Notice[] => (ask
  ? [{ id: `password:${ask.asked_at}`, group: "answer", level: "warning", Icon: Bot, content: <AskRow ask={ask} /> }] : []);
