// Time saved, apart from job minutes (M34.6, design-system.md, Statistics): CI runs the node's
// yes let GitHub skip, at their usual length, and related runs beside an estimate of the full
// runs they stood in for. Never added to the job minutes above, never summed into one figure.

import { CircleHelp, Clock, Info, ListFilter, Workflow } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { duration, roughly } from "../../lib/format";
import { dayName, int, runsText } from "../../lib/stats";
import type { Saved } from "../../lib/types";
import { Segmented } from "../../ui/Segmented";

type Range = "today" | "all";
const about = (seconds: number) => `about ${roughly(seconds)}`;
const pct = (part: number, whole: number) => ({ "--v": `${whole > 0 ? (100 * part) / whole : 0}%` }) as CSSProperties;

function Fact({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return <p className="flex items-start gap-2 text-sm text-ink-2">{icon}<span>{children}</span></p>;
}
const icon = (Shape: typeof Info) => <Shape aria-hidden className="mt-px size-icon-s shrink-0" />;

function CiTile({ ci, when }: { ci: Saved["ci"]; when: string }) {
  return (
    <section aria-label="CI runs not run" className="saved-tile">
      <h4 className="flex items-center gap-2 font-semibold">{icon(Workflow)}CI runs not run</h4>
      {ci.asked === 0 ? <p className="text-sm text-ink-2">GitHub CI did not ask the node {when}.</p> : (
        <>
          <div>
            <p className="num text-lg leading-tight font-semibold">{runsText(ci.yes)} not run</p>
            <p className="text-sm text-ink-2">{ci.seconds ? `${about(ci.seconds)} at their usual length` : "no usual length known yet"}, {when}</p>
          </div>
          <div className="grid gap-1">
            <div role="img" className="share-bar" aria-label={`${ci.yes} of ${ci.asked} questions answered yes`}>
              <i className="bg-chart-2" style={pct(ci.yes, ci.asked)} />
            </div>
            <p className="text-sm text-ink-2">
              GitHub CI asked the node <span className="num">{int(ci.asked)}</span> times; <b className="num font-semibold text-ink-1">{int(ci.yes)}</b> got
              a yes, and the other <span className="num">{int(ci.asked - ci.yes)}</span> ran as usual.
            </p>
          </div>
          <table className="data-table">
            <thead><tr><th scope="col">Project and job</th><th scope="col">Yes, of asked</th><th scope="col" className="end">Usual length</th></tr></thead>
            <tbody>
              {ci.by.map((row) => (
                <tr key={`${row.project} ${row.job}`}>
                  <td>
                    <span className="block whitespace-nowrap">{row.project}</span>
                    <small className="text-xs text-ink-2"><code>{row.job}</code>{row.usual_s !== null && `, usually ${roughly(row.usual_s)}`}</small>
                  </td>
                  <td>
                    <span className="num block text-sm whitespace-nowrap">{row.yes} of {row.asked}</span>
                    <div className="share-bar min-w-col-s max-md:hidden"><i className="bg-chart-2" style={pct(row.yes, row.asked)} /></div>
                  </td>
                  <td className="num end">{row.yes ? (row.seconds ? about(row.seconds) : "no usual length") : "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {ci.no_length > 0 && <Fact icon={icon(CircleHelp)}>{int(ci.no_length)} more {ci.no_length === 1 ? "yes had" : "yeses had"} no usual length yet: counted as not run, given no time.</Fact>}
      <Fact icon={icon(Info)}>Waits avoided are not counted.</Fact>
    </section>
  );
}

function RelatedTile({ related, when }: { related: Saved["related"]; when: string }) {
  const max = Math.max(...related.by.map((row) => Math.max(row.estimate_s, row.estimated_s)), 1);
  // The two bars compare only the runs that have an estimate: what they took, and the full runs.
  const whole = Math.max(related.estimate_s, related.estimated_s, 1);
  const some = related.no_estimate > 0 ? ` of the ${int(related.runs - related.no_estimate)} with an estimate` : "";
  return (
    <section aria-label="Related runs" className="saved-tile">
      <h4 className="flex items-center gap-2 font-semibold">{icon(ListFilter)}Related runs</h4>
      {related.runs === 0 ? <p className="text-sm text-ink-2">No related run {when}.</p> : (
        <>
          <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-ink-2">
            <b className="num text-lg font-semibold text-ink-1">{duration(related.seconds)}</b>in {int(related.runs)} related runs, {when}
          </p>
          {related.estimate_s > 0 && (
            <div role="img" className="saved-pair big"
              aria-label={`The related runs${some} took ${duration(related.estimated_s)}; the full runs would have taken ${about(related.estimate_s)}, an estimate`}>
              <i className="saved-fill" style={pct(related.estimated_s, whole)} />
              <p className="flex flex-wrap items-baseline gap-x-2 text-sm text-ink-2">
                <b className="num text-lg font-semibold text-ink-1">{about(related.estimate_s)}</b>if each{some} had been the full run
                <span className="est-tag">Estimate</span>
              </p>
              <i className="saved-est" style={pct(related.estimate_s, whole)} />
            </div>
          )}
          <table className="data-table">
            <thead><tr><th scope="col">Project</th><th scope="col" className="end">Ran</th>
              <th scope="col" className="max-md:hidden"><span className="sr-only">Ran against the full runs</span></th>
              <th scope="col" className="end">Full runs <span className="max-md:hidden">(estimate)</span></th></tr></thead>
            <tbody>
              {related.by.map((row) => (
                <tr key={`${row.project} ${row.narrows ?? ""}`}>
                  <td>
                    <span className="block whitespace-nowrap">{row.project}</span>
                    <small className="text-xs text-ink-2">
                      {int(row.runs)} related{row.narrows && <>, full <code>{row.narrows}</code>{row.usual_s !== null && ` usually ${roughly(row.usual_s)}`}</>}
                    </small>
                  </td>
                  <td className="num end">{duration(row.seconds)}</td>
                  <td className="w-full max-md:hidden">
                    <div className="saved-pair min-w-col-s">
                      {row.estimate_s > 0 && <i className="saved-fill" style={pct(row.estimated_s, max)} />}
                      {row.estimate_s > 0 && <i className="saved-est" style={pct(row.estimate_s, max)} />}
                    </div>
                  </td>
                  <td className="num end">{row.estimate_s ? about(row.estimate_s) : "no estimate"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {related.no_estimate > 0 && (
        <Fact icon={icon(CircleHelp)}>{runsText(related.no_estimate)} with no estimate: their full job has no usual length yet, or was not named.</Fact>
      )}
      <Fact icon={icon(Info)}><b className="font-semibold text-ink-1">A related run is never a pass.</b> The full check still runs before a commit.</Fact>
      {related.runs > 0 && <Fact icon={icon(Clock)}>Their {duration(related.seconds)} is job minutes, already in the totals above.</Fact>}
    </section>
  );
}

interface Props { today?: Saved; all?: Saved; range: Range; onRange: (next: Range) => void }

export function SavedBand({ today, all, range, onRange }: Props) {
  const found = range === "today" ? today : all;
  if (!found) return null;  // a node too old to say
  const since = (at: number | null | undefined) => range === "today" ? "today"
    : at ? `since ${dayName(at, { day: "numeric", month: "short", year: "numeric" })}` : "so far";
  return (
    <section aria-label="Time saved" className="saved-band">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">Time saved, apart from job minutes</h3>
          <p className="text-sm text-ink-2">Runs that did not happen took no time, so nothing here is in the totals above.</p>
        </div>
        <Segmented small choices={[{ value: "today", label: "Today" }, { value: "all", label: "All time" }]} value={range}
          label="Period for time saved" onChange={onRange} />
      </div>
      <div className="grid items-start gap-gap lg:grid-cols-2">
        <CiTile ci={found.ci} when={since(found.since)} />
        <RelatedTile related={found.related} when={since(found.related.since)} />
      </div>
    </section>
  );
}
