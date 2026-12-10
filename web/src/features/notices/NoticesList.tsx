// The notices, grouped by what each asks of the owner: Stops work, To answer, To know, Done
// lately. A group with nothing in it is left out; with no notice at all the list says so.

import { GROUPS, countOf } from "../../lib/notices";
import { NoticeRow, type Notice } from "./NoticeRow";

function GroupList({ name, notices, counted }: { name: string; notices: Notice[]; counted: boolean }) {
  return (
    <section className="grid">
      <h4 className="text-xs font-semibold text-ink-2">{name}{counted && countOf(notices) > 1 && <span className="num">, {countOf(notices)}</span>}</h4>
      <ul aria-label={name} className="grid">
        {notices.map((notice) => <NoticeRow key={notice.id} notice={notice} />)}
      </ul>
    </section>
  );
}

export function NoticesList({ shown }: { shown: Notice[] }) {
  if (!shown.length) return <p className="text-ink-2">Nothing waits for you, and nothing was done lately.</p>;
  return (
    <div className="grid gap-3">
      {GROUPS.map(({ id, name }) => {
        const notices = shown.filter((notice) => notice.group === id);
        return notices.length ? <GroupList key={id} name={name} notices={notices} counted={id !== "done"} /> : null;
      })}
    </div>
  );
}
