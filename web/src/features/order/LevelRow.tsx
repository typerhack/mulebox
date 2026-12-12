// One row of the Order window's levels: what it is by its icon, its name with what was typed
// marked in it, one fact, and High, Normal or Low as a segmented choice; a level stored as
// another number (the CLI takes -3 to 3) shows as that number and stays choosable. The choice
// keeps to the row's right edge, also when it wraps under a long name. The name is never broken:
// it keeps a line of its own width, so with less room the choice goes under it, and its fact goes
// to the next line; a name longer than the whole row ends in an ellipsis and shows whole on hover
// (M33.8).

import { Folder, GitBranch, Workflow, type LucideIcon } from "lucide-react";
import { useId } from "react";

import { levelChoices } from "../../lib/order";
import { foundBy, hitParts, type LevelEntry, type LevelKind } from "../../lib/orderFind";
import { Segmented } from "../../ui/Segmented";

const ICONS: Record<LevelKind, LucideIcon> = { project: Folder, branch: GitBranch, workflow: Workflow, github: Workflow };
const KIND_WORDS: Record<LevelKind, string> = { project: "Project", branch: "Branch", workflow: "GitHub workflow", github: "GitHub" };

function Name({ label, typed }: { label: string; typed: string }) {
  const parts = hitParts(label, typed);
  return parts ? <>{parts[0]}<mark className="hit">{parts[1]}</mark>{parts[2]}</> : <>{label}</>;
}

interface Props { entry: LevelEntry; typed: string; words: Record<string, number>; disabled: boolean; onChange: (level: number) => void }

export function LevelRow({ entry, typed, words, disabled, onChange }: Props) {
  const id = useId();
  const Icon = ICONS[entry.kind];
  const job = foundBy(entry, typed);
  const note = job ? `${job} is waiting` : entry.note;
  return (
    <li data-level={entry.key} className="flex flex-wrap items-center justify-end gap-x-2 border-b border-line py-1">
      <i role="img" aria-label={KIND_WORDS[entry.kind]} title={KIND_WORDS[entry.kind]} className="inline-grid text-ink-2"><Icon aria-hidden className="size-icon-s" /></i>
      <span id={id} className="mr-auto shrink-0 grow basis-col-s font-medium break-words">
        <span title={entry.label} className={`inline-block max-w-full truncate align-bottom ${entry.kind === "branch" ? "font-mono text-sm" : ""}`}><Name label={entry.label} typed={typed} /></span>
        {note && <small className="num ml-2 text-sm font-normal text-ink-2">{note}</small>}
      </span>
      <Segmented small choices={levelChoices(entry.saved, words)} value={entry.value} labelledBy={id} disabled={disabled} onChange={onChange} />
    </li>
  );
}
