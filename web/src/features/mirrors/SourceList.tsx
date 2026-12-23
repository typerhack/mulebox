// One list of image sources, tried from the top (option B of docs/design-system/m16/mirrors.html):
// the list's own sources with a handle and the three dots, then, for a project, a divider and
// what follows from every node's list, locked, so the list is exactly the order a job uses. A row
// moves by its handle, dragged or by keyboard (ui/useReorder.ts), and by the three dots. Every
// move is an edit that waits for the window's Save.

import { ChevronDown, ChevronUp, ChevronsUp, Ellipsis, GripVertical, Lock, X } from "lucide-react";
import { HUB, kindOf, listName } from "../../lib/mirrors";
import { IconButton } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu, type MenuItem } from "../../ui/Menu";
import { moved, useReorder } from "../../ui/useReorder";

interface Props {
  part: string;               // NODE_PART or a project
  own: string[];
  inherited: string[];        // a project's: every node's entries its list does not name
  can: boolean;               // this page has controls
  onChange: (list: string[]) => void;
}

export function SourceList({ part, own, inherited, can, onChange }: Props) {
  const { held, shown, heard, listRef, grip } = useReorder(own, can, onChange);
  const total = own.length + inherited.length;
  const name = listName(part);
  const node = part === "*";
  const label = (source: string, at: number) => `${source}, ${at} of ${total} in ${name}`;

  const items = (at: number): MenuItem[] => {
    const found: MenuItem[] = [];
    if (at > 0) {
      found.push({ id: "top", Icon: ChevronsUp, label: "Move to the top", hint: "Tried first", run: () => onChange(moved(own, at, 0)) });
      found.push({ id: "up", Icon: ChevronUp, label: "Move up", hint: `To ${at}`, run: () => onChange(moved(own, at, at - 1)) });
    }
    if (at < own.length - 1) found.push({ id: "down", Icon: ChevronDown, label: "Move down", hint: `To ${at + 2}`, run: () => onChange(moved(own, at, at + 1)) });
    return found;
  };
  const remove = (source: string, at: number): MenuItem[] => {
    if (node && own.length === 1) return [];  // every node's list keeps one source at least
    const rest = own.filter((_, i) => i !== at);
    const hub = node && source === HUB;
    return [{ id: "remove", Icon: X, label: "Remove from this list", run: () => onChange(rest), danger: hub,
              hint: node ? "Every node's jobs stop trying it" : part !== "*" && !rest.length ? `${part} then uses every node's list` : "Its jobs stop trying it here",
              ...(hub ? { ask: { words: "Remove Docker Hub? Jobs will then pull only from your mirrors, never from Docker Hub.", keep: "Keep Docker Hub", go: "Remove Docker Hub" } } : {}) }];
  };

  const then = inherited.length > 0;
  return (
    <>
      <ol ref={listRef} className={cx("mir-list", held && !held.key && "dragging")} aria-label={`${name}, tried from the top`}>
        {shown.map((source, i) => {
          const from = own.indexOf(source);
          const isHeld = held !== null && held.from === from;
          return (
            <li key={source} data-row className={cx(isHeld && "held")}>
              {can ? (
                <button type="button" className="mir-grip" aria-label={`Move ${label(source, i + 1)}. Space picks it up, then Up and Down move it.`}
                  {...grip(from)}>
                  <GripVertical aria-hidden className="size-icon" />
                </button>
              ) : <span />}
              <span className="mir-n num">{i + 1}</span>
              <span className="mir-what"><code>{source}</code><small>{kindOf(source)}</small></span>
              {can && !held ? (
                <ActionMenu groups={[items(from), remove(source, from)]} label={`Actions for ${label(source, i + 1)}`}>
                  <IconButton small label={`More for ${label(source, i + 1)}`} tip="Actions" aria-haspopup="menu"><Ellipsis aria-hidden className="size-icon" /></IconButton>
                </ActionMenu>
              ) : <span />}
            </li>
          );
        })}
        {then && <li className="mir-then">{own.length ? "Then every node's list, what is not named above" : "Every node's list, as nothing is named here yet"}</li>}
        {inherited.map((source, i) => (
          <li key={`node-${source}`} className="inh">
            <span className="mir-lock" title="From every node's list"><Lock role="img" aria-label="From every node's list" className="size-icon-s" /></span>
            <span className="mir-n num">{own.length + i + 1}</span>
            <span className="mir-what"><code>{source}</code><small>{kindOf(source)}</small></span>
            <span />
          </li>
        ))}
      </ol>
      <p className="sr-only" role="status" aria-live="polite">{heard}</p>
      {held && !held.key && own.length > 1 && then && <p className="text-sm text-ink-2">A held row moves among this list's own sources; what follows from every node's list is changed there.</p>}
    </>
  );
}
