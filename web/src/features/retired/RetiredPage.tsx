// The Retired page (`#/retired`; the user's ask beside option A, 2026-12-15): every retirement,
// the ones brought back too, newest first, so a project retired long ago is still found with
// when, why, by whom and what it freed. One retired now has Bring back; one brought back says
// how. Reached from Storage's Retired tab; Storage stays lit in the header.

import { Archive } from "lucide-react";
import { useState } from "react";

import { bytes, plural } from "../../lib/format";
import { problemText } from "../../lib/api";
import { current, readRetired, type Retirement } from "../../lib/retired";
import { useStore } from "../../lib/store";
import { tickStore } from "../../state/live";
import { useRetired } from "../../state/retired";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { RetiredRows } from "./RetiredRows";
import { AutoLine } from "./RetiredTab";

// Past retirements past the first page, read on "Show older" (every one in force is on the first).
function useOlder(first: number | null | undefined) {
  const [more, setMore] = useState<{ from: number; rows: Retirement[]; next: number | null; problem: string | null } | null>(null);
  const mine = more && more.from === first ? more : null;  // a fresh first page starts again
  const next = mine ? mine.next : first ?? null;
  const load = async () => {
    if (!next || !first) return;
    try {
      const page = await readRetired(next);
      setMore({ from: first, rows: [...(mine?.rows ?? []), ...page.retirements.filter((r) => r.ended_at !== null)],
                next: page.next_before ?? null, problem: null });
    } catch (failure) {
      setMore({ from: first, rows: mine?.rows ?? [], next, problem: `Older retirements could not be read. ${problemText(failure)}` });
    }
  };
  return { rows: mine?.rows ?? [], next, problem: mine?.problem ?? null, load };
}

export function RetiredPage() {
  const { body, problem } = useRetired();
  useStore(tickStore);
  const older = useOlder(body?.next_before);
  const now = Date.now() / 1000;
  const all = [...(body?.retirements ?? []), ...older.rows];
  // The totals of every retirement, from the node: the rows may be only the pages read so far.
  const totals = body?.totals ?? { retirements: all.length, in_force: current(body).length,
                                   freed: all.reduce((sum, r) => sum + r.freed, 0) };
  return (
    <Panel strong title="Retired projects" label="Retired projects" icon={<Archive aria-hidden className="size-icon" />}
      note={body ? `${totals.in_force} retired now, ${totals.retirements - totals.in_force} brought back` : undefined}
      bodyClassName="grid gap-3">
      <p className="text-sm"><a href="#/storage/retired" className="font-medium underline">Storage, Retired</a></p>
      {!body ? <p role="status" className="text-ink-2">{problem ? `The retired projects could not be read. ${problem}` : "Reading the retired projects"}</p> : (
        <>
          <AutoLine auto={body.auto} editable={body.editable} now={now} />
          {all.length ? (
            <>
              <p className="text-sm text-ink-2"><b className="num font-semibold text-ink-1">{plural(totals.retirements, "retirement")}</b>,{" "}
                <span className="num">{bytes(totals.freed)}</span> freed in all. A project brought back keeps its record here.</p>
              <RetiredRows list={all} now={now} editable={body.editable} />
              {older.next !== null && <p><Button onClick={() => void older.load()}>Show older retirements</Button></p>}
              {older.problem && <p role="alert" className="text-sm font-medium">{older.problem}</p>}
            </>
          ) : <p className="text-sm text-ink-2">No project has been retired yet. Retire one from Storage, Projects, or from Usage.</p>}
        </>
      )}
    </Panel>
  );
}
