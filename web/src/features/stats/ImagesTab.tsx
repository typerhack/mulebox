// The Docker images tab of Statistics (M33.20, option A): one row for each source, in the order an image
// asks them, never sorted by amount, as the first gets nearly everything. What each gave, how fast, and
// what it passed on to the next (coordinator/image_tries.py).

import { CircleDashed, Info, Package, TriangleAlert } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";

import { bytes, duration, plural } from "../../lib/format";
import { HUB } from "../../lib/mirrors";
import { dayName, int, share } from "../../lib/stats";
import type { ImageSource, ImageStats } from "../../lib/types";
import { openSettings } from "../../state/settings";
import { Segmented } from "../../ui/Segmented";

type Range = "today" | "all";
const WHY: [keyof ImageSource["passed_on"], string][] =
  [["absent", "did not have it"], ["lost", "out of reach"], ["refused", "refused"], ["failed", "failed another way"]];
const nameOf = (row: ImageSource) => (row.source === HUB ? "Docker Hub" : row.source);
const images = (n: number) => `${int(n)} image${n === 1 ? "" : "s"}`;

function Line({ icon: Shape, children }: { icon: typeof Info; children: ReactNode }) {
  return <p className="flex items-start gap-2 text-ink-2"><Shape aria-hidden className="mt-px size-icon shrink-0" /><span>{children}</span></p>;
}

function Passed({ row, next }: { row: ImageSource; next: boolean }) {
  const count = row.asked - row.served;
  if (!count) return next ? "None passed on." : "Served every image it was asked for.";
  const why = WHY.filter(([how]) => row.passed_on[how]).map(([how, words]) => `${int(row.passed_on[how])} ${words}`).join(", ");
  const none = row.served === 0;
  return (
    <span className="flex items-start gap-2">
      {none && <TriangleAlert aria-hidden className="mt-px size-icon-s shrink-0 text-warning" />}
      <span>
        <b className="font-semibold text-ink-1">{none && "All "}{int(count)} {next ? "to the next" : "not served"}</b>: {why}.
        {row.waited_s >= 1 && ` Jobs waited ${duration(row.waited_s)} for it in all.`}
      </span>
    </span>
  );
}

function Amount({ row, whole }: { row: ImageSource; whole: number | null }) {
  if (!row.served) return <b className="num font-semibold">0 MB</b>;
  if (row.served === row.unsized) return <span className="text-ink-2">Size not known</span>;
  return <><b className="num font-semibold">{bytes(row.bytes)}</b>{whole ? <span className="num text-sm text-ink-2"> {share(row.bytes, whole)}</span> : null}</>;
}

function Row({ row, next, max, whole }: { row: ImageSource; next: boolean; max: number; whole: number | null }) {
  return (
    <tr>
      <td className="wide align-top!">
        <span className="flex items-baseline gap-3">
          <span className="num min-w-5 rounded-s border border-line-strong px-1 text-center text-sm font-semibold">
            {row.place ?? <span aria-label="Not in every node's list">-</span>}
          </span>
          <span className="min-w-0">
            <span className="font-semibold break-words">{nameOf(row)}</span>
            {row.projects.length > 0 && <small className="block text-xs text-ink-2">only for {row.projects.join(", ")}, in its own order</small>}
            {row.left && <small className="block text-xs text-ink-2">no longer in a list</small>}
          </span>
        </span>
      </td>
      {row.asked === 0 ? <td colSpan={5} className="wide text-sm text-ink-2">Not asked. No image got as far as this source.</td> : (
        <>
          <td className="wide lg:w-1/4 align-top!">
            <div className="share-bar my-2 min-w-col-s">
              {row.bytes > 0 && <i className="bg-meter-fill" style={{ "--v": `${(100 * row.bytes) / max}%` } as CSSProperties} />}
            </div>
            {row.unsized > 0 && row.unsized < row.served && <small className="text-xs text-ink-2">and {images(row.unsized)} more, size not known</small>}
          </td>
          <td className="end align-top! whitespace-nowrap" data-label="Downloaded"><Amount row={row} whole={whole} /></td>
          <td className="num end align-top! whitespace-nowrap" data-label="Images served">{int(row.served)} of {int(row.asked)}</td>
          <td className="num end align-top! whitespace-nowrap" data-label="Speed">
            {row.speed ? `${bytes(row.speed)}/s` : <span className="text-ink-2">Not known</span>}
          </td>
          <td className="wide lg:w-1/3 align-top! text-sm text-ink-2" data-label="Passed on"><Passed row={row} next={next} /></td>
        </>
      )}
    </tr>
  );
}

function Sources({ found }: { found: ImageStats }) {
  const rows = found.sources, sum = (pick: (row: ImageSource) => number) => rows.reduce((all, row) => all + pick(row), 0);
  const served = sum((row) => row.served), unsized = sum((row) => row.unsized), size = sum((row) => row.bytes);
  const last = rows.reduce((at, row, index) => (row.place === null ? at : index), 0);
  return (
    <>
      <table className="data-table stacks">
        <thead><tr>
          <th scope="col">Source</th><th scope="col">Downloaded</th><th scope="col"><span className="sr-only">Amount</span></th>
          <th scope="col" className="end">Images served</th><th scope="col" className="end">Speed</th><th scope="col">Passed on</th>
        </tr></thead>
        <tbody>
          {rows.map((row, index) => (
            <Row key={row.source} row={row} next={row.place === null ? !row.left : index < last}
              max={Math.max(...rows.map((one) => one.bytes), 1)} whole={unsized ? null : size} />
          ))}
        </tbody>
      </table>
      <p className="text-sm text-ink-2">
        All sources: at least {bytes(size)} in {images(served - unsized)}{unsized > 0 && `, and ${images(unsized)} more whose size is not known`}.{" "}
        {found.unserved ? <b className="font-semibold text-ink-1">{plural(found.unserved, "image")} no source served.</b> : "Every image came from one of them."}
      </p>
    </>
  );
}

interface Props { today?: ImageStats; all?: ImageStats; range: Range; onRange: (next: Range) => void }

export function ImagesTab({ today, all, range, onRange }: Props) {
  const found = range === "today" ? today : all;
  const settings = (
    <button type="button" className="text-ink-1 underline underline-offset-2 hover:text-accent"
      onClick={(event) => openSettings({ cat: "mirrors" }, event.currentTarget)}>Settings, Docker mirrors</button>
  );
  if (!found || !all) return <Line icon={Info}>This node's mulebox is too old to count them. Upgrade it with <code>mulebox setup</code>.</Line>;
  if (all.hub_alone) {
    return <Line icon={Package}><b className="font-semibold text-ink-1">Docker Hub is the only source.</b> With a mirror in {settings}, this tab compares them.</Line>;
  }
  const asked = found.sources.some((row) => row.asked);
  return (
    <section aria-label="Images downloaded, by source" className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">Images downloaded, by source</h3>
        <Segmented small choices={[{ value: "today", label: "Today" }, { value: "all", label: "All time" }]} value={range}
          label="Period for the images" onChange={onRange} />
      </div>
      <p className="max-w-prose text-sm text-ink-2">
        In the order of {settings}. An image is asked of the first source, and of the next only when that one fails, so the first gets
        nearly everything. Images of Docker Hub that jobs needed and the node lacked{all.since
          ? `, counted since ${dayName(all.since, { day: "numeric", month: "short", year: "numeric" })}` : ""}; GitHub runs are not counted.
      </p>
      {asked ? <Sources found={found} /> : (
        <Line icon={CircleDashed}>
          <b className="font-semibold text-ink-1">No image downloaded {range === "today" ? "today" : "yet"}.</b> One the node already has is not
          downloaded again. Sources: {found.sources.map(nameOf).join(", then ")}.
        </Line>
      )}
    </section>
  );
}
