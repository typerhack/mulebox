// One thing a project keeps fresh: its name, how often and how old at most, the switch for every node,
// then a line per node: its state, its age as a bar and in words, what that means, and Fetch now. The
// arrow opens what the project set and each node's last good fetch.

import { ChevronDown, ChevronRight, Download } from "lucide-react";
import { useId, useState } from "react";

import { bytes, dayTime, duration } from "../../lib/format";
import { projectName, sentence, span, type FreshCopy, type FreshEntry, type FreshRow } from "../../lib/freshData";
import { at, fetchNow, setFresh } from "../../state/freshEdits";
import { IconButton } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
import { cx } from "../../ui/cx";
import { AgeBar, StateIcon } from "./parts";

function Copy({ copy, now, can, problem }: { copy: FreshCopy; now: number; can: boolean; problem?: string }) {
  const { bold, rest, why } = sentence(copy, now), { project, name } = copy.row;
  const busy = copy.state === "fetching" || copy.row.asked;
  return (
    <li className="fresh-copy">
      <StateIcon state={copy.state} />
      <span className="fresh-node" title={copy.node}>{copy.node}</span>
      <AgeBar copy={copy} />
      <span className="fresh-age">{copy.age === null ? "No copy" : span(copy.age)}</span>
      <div className="fresh-say">
        {bold && <b>{bold}</b>} {rest}
        {why && <code>{why}</code>}
        {problem && <span role="alert" className="block font-medium text-ink-1">Not asked. {problem}</span>}
      </div>
      <IconButton small label={`Fetch ${name} now on ${copy.node}`} disabled={!can || busy || !copy.online}
        tip={!copy.online ? `${copy.node} is offline` : busy ? "Already on its way" : "Fetch now"} onClick={() => void fetchNow(copy.node, project, name)}>
        <Download aria-hidden className="size-icon-s" />
      </IconButton>
    </li>
  );
}

function Details({ copies, row, now }: { copies: FreshCopy[]; row: FreshRow; now: number }) {
  const commands = [...new Set(copies.map((copy) => copy.row.fetch))];
  return (
    <div className="fresh-more">
      <dl>
        <dt>Fetched again</dt><dd>Every {span(row.every_s)}</dd>
        <dt>Oldest allowed</dt><dd>{span(row.max_age_s)}. A run is never given an older copy.</dd>
        <dt>A run last asked</dt><dd>{row.used_at === null ? "Not known" : dayTime(row.used_at, now).replace(/^./, (first) => first.toUpperCase())}</dd>
        {copies.map((copy) => (
          <div key={copy.node} className="contents">
            <dt>{copy.node}</dt>
            <dd>{copy.row.copy_at === null ? "No good fetch yet"
              : `Last good fetch ${dayTime(copy.row.copy_at, now)}${copy.row.took_s === null ? "" : `, in ${duration(copy.row.took_s)}`}${copy.row.size === null ? "" : `, ${bytes(copy.row.size)}`}`}</dd>
          </div>
        ))}
      </dl>
      {commands.map((command) => (
        <div key={command} className="grid gap-1">
          {commands.length > 1 && <p>On {copies.filter((copy) => copy.row.fetch === command).map((copy) => copy.node).join(", ")}</p>}
          <pre className="fresh-code">{command}</pre>
        </div>
      ))}
    </div>
  );
}

interface Props { entry: FreshEntry; now: number; can: boolean; opened: boolean; problems: Record<string, string> }

export function FreshBox({ entry, now, can, opened, problems }: Props) {
  const id = useId();
  const [open, setOpen] = useState(opened);
  const { row } = entry;
  const Arrow = open ? ChevronDown : ChevronRight;
  return (
    <article aria-labelledby={id} className="fresh-box" data-off={entry.off || undefined}>
      <header>
        {row && <button type="button" className="fresh-open" aria-expanded={open} aria-label={`What ${projectName(entry.project)} set for ${entry.name}`} onClick={() => setOpen(!open)}>
          <Arrow aria-hidden className="size-icon" />
        </button>}
        <div className={cx("fresh-title", !row && "pl-2")}>
          <h5 id={id}>{entry.name}</h5>
          <span id={`${id}-says`}>{row ? `every ${span(row.every_s)}, at most ${span(row.max_age_s)} old` : "no node keeps a copy of it now"}</span>
        </div>
        {entry.off && <span className="text-sm text-ink-2">Off</span>}
        <Switch checked={!entry.off} disabled={!can} labelledBy={id} describedBy={`${id}-says`} onChange={(on) => setFresh(entry.key, on)} />
      </header>
      <ul>
        {entry.copies.map((copy) => <Copy key={copy.node} copy={copy} now={now} can={can} problem={problems[at(copy.node, entry.key)]} />)}
      </ul>
      {open && row && <Details copies={entry.copies} row={row} now={now} />}
    </article>
  );
}
