// Every finished job of a period, newest first, 50 at a time, as a table with a Kind column
// (HistoryTable.tsx, M33.14), with the period and its count (PeriodBar.tsx), the kind of run
// with how many of each, the Statistics page's filters, the job name, the result and a live
// search (lib/history.ts). The filters live in the hash, so a reload or a shared link keeps
// them. Every page is asked for one set of filters (its key, the first page's URL): a change of
// them drops the cursor at once, so Load more never pages them with another's, and an answer
// not for the filters now shown is dropped.
// Filtered to one project, the page can retire it (M33.4), or says it is retired; a retired
// project's jobs stay here, marked, and its name is not offered in the picker.

import { useCallback, useEffect, useRef, useState } from "react";

import { getJson } from "../../lib/api";
import { AGENT_JOBS, AGENT_KINDS, HISTORY_FILTERS, RESULTS, anyFilter, cleared, historyUrl, parseHistoryHash, periodOf, setHistoryHash,
         type HistoryKey } from "../../lib/history";
import type { Counts, Period } from "../../lib/periods";
import { KINDS } from "../../lib/runKinds";
import { useHash } from "../../lib/router";
import { label, type Dim } from "../../lib/stats";
import type { Job } from "../../lib/types";
import { tokenStore } from "../../lib/api";
import { useStore } from "../../lib/store";
import { askRetire, useRetiredNames } from "../../state/retired";
import { Button } from "../../ui/Button";
import { Archive } from "lucide-react";
import { FilterSelect } from "../../ui/FilterSelect";
import { Panel } from "../../ui/Panel";
import { HistorySearch } from "./HistorySearch";
import { HistoryTable } from "./HistoryTable";
import { PeriodBar } from "./PeriodBar";

interface Page { jobs: Job[]; next_before: number | null; choices?: Record<string, string[]>;
                 counts?: Counts; kinds?: Record<string, number> }

// The Kind filter's choices, each with how many of that kind the period has (B's counts): every
// agent job first (an older link's Type filter), then each kind.
const counted = (word: string, n: number | undefined) => (n === undefined ? word : `${word} (${n.toLocaleString("en-US")})`);
const kindOptions = (kinds: Record<string, number> | null): [string, string][] => [
  [AGENT_JOBS, counted("Agent jobs", kinds ? AGENT_KINDS.reduce((sum, kind) => sum + (kinds[kind] ?? 0), 0) : undefined)],
  ...KINDS.map(({ kind, word }): [string, string] => [kind, counted(word, kinds ? kinds[kind] ?? 0 : undefined)])];

function optionsFor(key: Dim | "result", choices: Record<string, string[]>, chosen?: string, retired: string[] = []): [string, string][] {
  if (key === "result") return RESULTS;
  const keys = (choices[key] ?? []).filter((value) => key !== "project" || !retired.includes(value));
  const all = chosen && !keys.includes(chosen) ? [chosen, ...keys] : keys;  // a value from a link
  return all.map((value) => [value, label(key, value)]);
}

export function HistoryPage() {
  const hash = useHash();
  const filters = parseHistoryHash(hash);
  const asked = historyUrl(filters, null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [next, setNext] = useState<{ key: string; before: number } | null>(null);
  const [choices, setChoices] = useState<Record<string, string[]>>({});
  const [counts, setCounts] = useState<Counts | null>(null);
  const [kinds, setKinds] = useState<Record<string, number> | null>(null);
  const [note, setNote] = useState("Loading");
  const turn = useRef(0);  // the newest request; an older one's answer is ignored
  const shown = useRef(asked);  // the filters on the page now: an answer for others is ignored

  const load = useCallback(async (key: string, url: string, more: boolean) => {
    const mine = ++turn.current;
    setNote("Loading");
    const current = () => mine === turn.current && key === shown.current;
    try {
      const page = await getJson<Page>(url);
      if (!current()) return;
      const fresh = page.jobs.map((job) => ({ ...job, section: "recent" as const }));
      setJobs((had) => (more ? [...had, ...fresh] : fresh));
      if (page.choices) setChoices(page.choices);
      if (!more) { setCounts(page.counts ?? null); setKinds(page.kinds ?? null); }
      setNext(page.next_before === null ? null : { key, before: page.next_before });
      setNote(more || fresh.length ? "" : "empty");
    } catch (failure) {
      if (current()) setNote(`Could not load the history: ${failure instanceof Error ? failure.message : "no answer"}`);
    }
  }, []);

  useEffect(() => {
    shown.current = asked;
    setNext(null);  // the cursor was the other filters'
    void load(asked, asked, false);
  }, [asked, load]);
  const more = next?.key === asked ? next.before : null;
  const latest = useRef(filters);
  useEffect(() => { latest.current = filters; });
  const pick = (key: HistoryKey, value: string) => setHistoryHash({ ...latest.current, [key]: value });
  const clear = () => setHistoryHash(cleared(latest.current));
  const period = periodOf(filters);
  const choose = (next: Period, from?: string, to?: string) =>
    setHistoryHash({ ...latest.current, period: next, from: next === "custom" ? from : undefined, to: next === "custom" ? to : undefined });
  const filtered = anyFilter(filters);
  const retired = useRetiredNames(), can = Boolean(useStore(tokenStore));
  const project = filters.project;

  return (
    <Panel title="History" label="History" strong
      note={jobs.length ? `${jobs.length} shown${more === null ? "" : ", more below"}` : null}>
      <div className="mb-4 grid gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <HistorySearch value={filters.q ?? ""} onSearch={(text) => pick("q", text)} />
          {filtered && note !== "empty" && <Button tone="ghost" onClick={clear}>Clear filters</Button>}
          {project && (retired.includes(project) ? (
            <a href="#/storage/retired" className="ml-auto inline-flex items-center gap-1 text-sm font-medium text-ink-2">
              <Archive aria-hidden className="size-icon-s" />{project} is retired
            </a>
          ) : can && (
            <Button className="ml-auto" aria-haspopup="dialog" onClick={(event) => askRetire(project, event.currentTarget)}>
              <Archive aria-hidden className="size-icon-s" />Retire {project}
            </Button>
          ))}
        </div>
        <PeriodBar period={period} from={filters.from} to={filters.to} counts={counts} onPeriod={choose} />
        <div className="grid grid-cols-2 gap-3 md:flex md:flex-wrap">
          <FilterSelect title="Kind" everything="All kinds" value={filters.run_kind ?? ""}
            options={kindOptions(kinds)} onChange={(value) => pick("run_kind", value)} />
          {HISTORY_FILTERS.map(([key, title, everything]) => (
            <FilterSelect key={key} title={title} everything={everything} value={filters[key] ?? ""}
              options={optionsFor(key, choices, filters[key], retired)} onChange={(value) => pick(key, value)} />
          ))}
        </div>
      </div>
      {jobs.length > 0 && note !== "empty" && <HistoryTable jobs={jobs} />}
      {note === "empty" ? (
        <div role="status" className="grid justify-items-start gap-2 pt-1 text-sm text-ink-2">
          <p>{filtered ? "No finished jobs match these filters in this period." : period === "all" ? "No job has finished yet." : "No job finished in this period."}</p>
          {!filtered && period !== "all" && <Button onClick={() => choose("all")}>Show all</Button>}
          {filtered && <Button onClick={clear}>Clear filters</Button>}
        </div>
      ) : note && <p role="status" className="pt-3 text-sm text-ink-2">{note}</p>}
      {more !== null && note !== "empty" && <Button className="mt-3" onClick={() => void load(asked, historyUrl(filters, more), true)}>Load more</Button>}
    </Panel>
  );
}
