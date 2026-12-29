// The notices of who may do what from away (docs/design-system/m36/permission.html): a dev machine's question under
// "To answer", with its form in place; and at home, under "To know" until seen, what was allowed or
// revoked from away and codes locked after wrong ones. Taking back asks no code.

import { Bot, LockKeyhole, Route, ShieldOff } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { doneRest, givenAway, mayNow, questionOf, asked, type AccessNews, type GivenAway, type PermissionAsk } from "../../lib/permission";
import { useStore } from "../../lib/store";
import { dropAnswered, markSeen, takeBack } from "../../state/permission";
import { say } from "../../state/notices";
import { Button, LinkButton } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";
import { PermissionForm } from "./PermissionForm";

function answered(now: PermissionAsk) {
  dropAnswered(now.id);
  if (now.state === "allowed") say({ head: mayNow(now.kind, now.about, now.device), rest: doneRest(now.job_waits) });
  else if (now.state === "declined") say({ head: `Not now, for ${now.device} and ${now.about}.`, rest: "It is refused without asking you again for 7 days." });
}

function Question({ ask, open: first }: { ask: PermissionAsk; open: boolean }) {
  const [open, setOpen] = useState(first);
  if (open) return <PermissionForm ask={ask} small onAnswer={answered} />;
  return (
    <NoticeBody head={questionOf(ask)} rest={`Asked ${asked(ask.last_asked, Date.now() / 1000)}.${ask.job_waits ? " A job waits for the answer." : ""}`}>
      <Button onClick={() => setOpen(true)}>Answer</Button>
    </NoticeBody>
  );
}

const Problem = ({ text }: { text: string | null }) => (text
  ? <span role="alert" className="basis-full text-sm font-semibold">Not done. {text}</span> : null);

function Given({ given }: { given: GivenAway }) {
  const token = useStore(tokenStore), [problem, setProblem] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const act = (go: () => Promise<string | null>) => { setBusy(true); void go().then((said) => { setProblem(said); setBusy(false); }); };
  const { rows, device } = given, one = rows.length === 1 ? rows[0] : null, now = Date.now() / 1000;
  const take = (row: AccessNews) => (
    <Button disabled={!token || busy} aria-label={one ? undefined : `Take back: ${row.about}, ${row.what === "compose" ? "compose jobs" : "its jobs"}`}
      onClick={() => act(() => takeBack(row))}>Take back</Button>);
  return (
    <NoticeBody head={one ? mayNow(one.what as "compose", one.about, device) : `${device} may now do more from away.`}
      rest={one ? `Allowed from away with your code, ${asked(one.at, now)}.` : "Allowed from away with your code:"}>
      {!one && (
        <ul className="pa-given">
          {rows.map((row) => (
            <li key={row.id}>
              <span>{row.what === "compose" ? "Compose jobs" : "Jobs"} of <b className="font-semibold">{row.about}</b>, <span className="text-ink-2">{asked(row.at, now)}</span></span>
              {take(row)}
            </li>
          ))}
        </ul>
      )}
      {one && take(one)}
      <Button tone="ghost" disabled={!token || busy} onClick={() => act(() => markSeen(rows.map((row) => row.id)))}>Seen</Button>
      <Problem text={problem} />
    </NoticeBody>
  );
}

function Told({ row }: { row: AccessNews }) {
  const token = useStore(tokenStore), [problem, setProblem] = useState<string | null>(null);
  const who = row.device ?? row.by ?? "a dev machine", when = asked(row.at, Date.now() / 1000);
  const words = row.what === "locked"
    ? { head: `Codes from ${who} were locked after wrong tries.`, rest: `That was ${when}, and nothing was allowed. If it was not you, revoke it on Remote access.` }
    : { head: `${who} was revoked from away.`, rest: `By ${row.by ?? "a dev machine"}, ${when}. If it was not you, look at your devices on Remote access.` };
  return (
    <NoticeBody {...words}>
      <LinkButton href="#/remote">Open Remote access</LinkButton>
      <Button tone="ghost" disabled={!token} onClick={() => void markSeen([row.id]).then(setProblem)}>Seen</Button>
      <Problem text={problem} />
    </NoticeBody>
  );
}

export function permissionNotices(asks: PermissionAsk[], news: AccessNews[]): Notice[] {
  return [
    ...asks.map((ask): Notice => ({ id: `permission:${ask.id}`, group: "answer", level: "warning", Icon: Bot, bare: asks.length === 1,
      content: <Question ask={ask} open={asks.length === 1} /> })),
    ...givenAway(news).map((given): Notice => ({ id: `given:${given.rows[0].fingerprint ?? given.device}`, group: "know", level: "calm", Icon: Route,
      count: given.rows.length, content: <Given given={given} /> })),
    ...news.filter((row) => row.what === "locked" || row.what === "revoked").map((row): Notice => ({
      id: `access:${row.id}`, group: "know", level: "warning", Icon: row.what === "locked" ? LockKeyhole : ShieldOff, content: <Told row={row} /> })),
  ];
}
