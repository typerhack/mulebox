// A device's projects with their switches in columns (M36, option C of
// docs/design-system/m36/permission.html), on the node's dashboard and on the one a dev machine
// opens away from home. Off is at once and asks nothing. On opens one question under the row, with
// the owner's code; with `many` further switches of the same column join it, as one code covers
// them. A switch the device may not use here is a word, never a dead control.

import { Folder, Search } from "lucide-react";
import { useId, useState } from "react";

import { FIRST_ROWS, choices, found, type ProjectRow, type Show } from "../../lib/deviceProjects";
import { plural } from "../../lib/format";
import { Button } from "../../ui/Button";
import { clearOnEscape } from "../../ui/clearOnEscape";
import { cx } from "../../ui/cx";
import { Segmented } from "../../ui/Segmented";
import { Switch } from "../../ui/Switch";
import { CodeAsk } from "./CodeAsk";
import { Refused } from "./CodeField";

export type Column = "use" | "compose";
export interface Change {
  on?: (names: string[], code: string) => Promise<string | null>;   // not given: not open here
  off?: (name: string) => Promise<string | null>;
}
interface Props {
  device: string;
  rows: ProjectRow[];
  use: Change;
  compose?: Change;       // not given: no such column (a node in another place)
  used?: string;          // the heading of the column that says when; not given: no such column
  many?: boolean;
  node?: boolean;
}
interface Pending { column: Column; names: string[] }

const list = (names: string[]) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`);
const COMPOSE = "Compose from away";

function Cell({ label, name, on, change, off, busy, flip }: { label: string; name: string; on: boolean; change: Change; off?: boolean; busy: boolean; flip: (next: boolean) => void }) {
  const id = useId(), can = on ? change.off : change.on;
  return (
    <span className="dp-cell">
      <span id={id} className="dp-lab"><span className="sr-only">{name}: </span>{label}</span>
      {can && !off ? <Switch checked={on} onChange={flip} labelledBy={id} disabled={busy} />
        : <span className="text-sm text-ink-2">{on ? "On" : "Off"}</span>}
    </span>
  );
}

export function ProjectList({ device, rows, use, compose, used, many, node }: Props) {
  const [show, setShow] = useState<Show>("all"), [typed, setTyped] = useState(""), [whole, setWhole] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ name: string; text: string } | null>(null);
  const label = node ? "May run" : "From away", hits = found(rows, show, typed);
  const shown = whole || typed.trim() ? hits : hits.slice(0, FIRST_ROWS);
  const asks = (column: Column, name: string) => pending?.column === column && pending.names.includes(name);

  const flip = async (column: Column, name: string, next: boolean) => {
    setProblem(null);
    if (asks(column, name)) {
      const names = pending!.names.filter((one) => one !== name);
      setPending(names.length ? { column, names } : null);
    } else if (next) {
      setPending({ column, names: many && pending?.column === column ? [...pending.names, name] : [name] });
    } else {
      setBusy(true);
      const refused = await (column === "use" ? use : compose)?.off?.(name);
      setBusy(false);
      setProblem(refused ? { name, text: refused } : null);
    }
  };
  const question = () => {
    if (!pending) return null;
    const { column, names } = pending, more = many ? " More switches turned on join this question." : "";
    const title = column === "compose" ? `Let ${device} run compose jobs of ${list(names)} from away?`
      : node ? `Let ${device} run jobs of ${list(names)}?` : `Let ${device} use ${list(names)} from away?`;
    const means = column === "compose" ? "They run walled, with no way into the home network. It stays allowed until you take it back."
      : node ? "The node takes them from then on." : `It may send jobs of ${names.length > 1 ? "them" : "it"} through the relay until you take it back.`;
    return <CodeAsk key={column} code title={title} means={means + more} action={names.length > 1 ? `Allow ${plural(names.length, "project")}` : "Allow"}
      go={(code) => (column === "use" ? use : compose)!.on!(names, code)} onDone={() => setPending(null)} onKeep={() => setPending(null)} />;
  };
  const last = pending && (pending.names.findLast((name) => shown.some((row) => row.name === name)) ?? shown.at(-1)?.name);

  return (
    <div className="grid min-w-0 gap-2">
      {rows.length > FIRST_ROWS && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <label className="relative min-w-0 flex-1 basis-col-m max-w-col-l max-touch:max-w-none">
            <span className="sr-only">Search {device}'s projects</span>
            <Search aria-hidden className="pointer-events-none absolute inset-y-0 left-2 my-auto size-icon-s text-ink-2" />
            <input type="search" value={typed} placeholder={`Search ${plural(rows.length, "project")}`} autoComplete="off" spellCheck={false}
              onChange={(event) => setTyped(event.target.value)} onKeyDown={(event) => clearOnEscape(event, typed, () => setTyped(""))}
              className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 pr-2 pl-7 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
          </label>
          <Segmented<Show> small label="Which projects to list" value={show} onChange={setShow} choices={choices(rows, node)} />
        </div>
      )}
      <ul className={cx("dp-list", !used && "dp-now", !compose && "dp-one")}>
        <li className="dp dp-head" aria-hidden><span>Project</span>{used && <span>{used}</span>}<span>{label}</span>{compose && <span>{COMPOSE}</span>}</li>
        {shown.map((row) => (
          <li key={row.name}>
            <div className="dp">
              <span className="inline-flex min-w-0 items-center gap-2"><Folder aria-hidden className="size-icon-s flex-none text-ink-2" /><b className="font-semibold wrap-anywhere">{row.name}</b></span>
              {used && <span className="dp-used num text-sm text-ink-2">{row.says}</span>}
              <Cell label={label} name={row.name} on={row.on || asks("use", row.name)} change={use} busy={busy} flip={(next) => void flip("use", row.name, next)} />
              {compose && <Cell label={COMPOSE} name={row.name} on={row.compose || asks("compose", row.name)} change={compose} off={!row.on} busy={busy}
                flip={(next) => void flip("compose", row.name, next)} />}
            </div>
            {last === row.name && question()}
            {problem?.name === row.name && <Refused text={problem.text} />}
          </li>
        ))}
      </ul>
      {!shown.length && <p className="text-sm text-ink-2">{typed.trim() ? `No project here has "${typed.trim()}" in its name.` : "No project here."}</p>}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-ink-2">{used && `${node ? "Run" : "Used"} lately first, then by name. `}{use.off && "Off is at once; on asks your code."}</p>
        {hits.length > shown.length && <Button onClick={() => setWhole(true)}>Show {hits.length - shown.length} more</Button>}
      </div>
    </div>
  );
}
