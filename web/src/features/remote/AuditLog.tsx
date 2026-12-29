// The Audit log tab of the Remote access page (M27.10 part 2, page B): the gateway's two logs,
// newest first, a row per line (time, who, what, allowed or refused with the error code), "All"
// or "Refused", and "Show earlier" while the gateway has more. Read each time the tab opens.

import { Ban, Check, CircleDot, ScrollText } from "lucide-react";
import { useEffect, useState } from "react";

import { auditTime, auditWords, isRefused, type AuditEntry } from "../../lib/remoteAudit";
import { readAudit } from "../../state/remote";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { cx } from "../../ui/cx";
import { Empty } from "../../ui/Panel";
import { Segmented } from "../../ui/Segmented";
import { Refused } from "./CodeField";

type Show = "all" | "refused";
const ICONS = { allowed: Check, refused: Ban, noted: CircleDot };

export function AuditRow({ entry, now, relays }: { entry: AuditEntry; now: number; relays?: Record<string, string> }) {
  const words = auditWords(entry, now, relays), Icon = ICONS[words.verdict];
  return (
    <li className="rl-row rl-audit">
      <time className="num font-mono text-ink-2" dateTime={new Date(entry.at * 1000).toISOString()}>{auditTime(entry.at, now)}</time>
      <b className="min-w-0 font-semibold wrap-anywhere">{words.who}</b>
      <span className="min-w-0 wrap-anywhere"><WithCode text={words.what} codeClassName="font-mono text-ink-1" /></span>
      <span className="flex items-start gap-2">
        <Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", words.verdict === "refused" ? "text-danger" : "text-ink-2")} />
        <span className={words.verdict === "refused" ? "text-ink-1" : "text-ink-2"}><WithCode text={words.says} codeClassName="font-mono text-ink-1" /></span>
      </span>
    </li>
  );
}

export function AuditLog({ now, relays }: { now: number; relays?: Record<string, string> }) {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [show, setShow] = useState<Show>("all");
  const load = async (before?: number) => {
    setBusy(true);
    const page = await readAudit(before);
    setBusy(false);
    if (typeof page === "string") { setProblem(page); return; }
    setProblem(null);
    setEntries((had) => (before === undefined ? page.entries : [...(had ?? []), ...page.entries]));
    setMore(page.more);
  };
  useEffect(() => { void load(); }, []);

  if (!entries) return problem ? <Refused text={problem} /> : <p className="py-2 text-sm text-ink-2">Reading the audit log.</p>;
  const rows = show === "refused" ? entries.filter(isRefused) : entries;
  const last = entries.at(-1);
  return (
    <section aria-label="Audit log" className="grid gap-1">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p className="flex items-center gap-2 text-sm text-ink-2"><ScrollText aria-hidden className="size-icon-s" />
          Every request from away and every change to remote access: who, what, allowed or refused. Never the content.</p>
        <Segmented<Show> small label="Show" value={show} onChange={setShow}
          choices={[{ value: "all", label: "All" }, { value: "refused", label: "Refused" }]} />
      </div>
      {rows.length ? <ul className="rl">{rows.map((entry, index) => <AuditRow key={`${entry.at}-${entry.event}-${index}`} entry={entry} now={now} relays={relays} />)}</ul>
        : <Empty icon={<ScrollText aria-hidden className="size-icon" />}
            title={show === "refused" ? (more ? "Nothing refused among these lines." : "Nothing was refused.") : "Nothing in the audit log yet."}
            hint={show === "refused" ? undefined : "Pairings, codes, away mode and every request from away are listed here."} />}
      <Refused text={problem} />
      <div className="flex flex-wrap items-center gap-3 pt-1 text-sm text-ink-2">
        <span className="num">{show === "refused" ? `${rows.length} refused of ${entries.length} shown` : `${entries.length} shown`}{more ? "" : ", all the log keeps"}</span>
        {more && last && <Button disabled={busy} onClick={() => void load(last.at)}>Show earlier</Button>}
      </div>
    </section>
  );
}
