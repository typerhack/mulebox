// The lists under Docker mirrors in the Settings window's list (option B of
// docs/design-system/m16/mirrors.html), as nodes stand under Nodes: every node's, then each
// project with a list of its own, then a line to give a project one. Each says what it holds and
// carries a dot while it has an unsaved edit.

import { Plus } from "lucide-react";
import type { ReactNode } from "react";

import { plural } from "../../lib/format";
import { NEW_PART, NODE_PART, storedOwn } from "../../lib/mirrors";
import type { Place } from "../../lib/settingsCats";
import { listOf, listedProjects, useMirrors } from "../../state/mirrorEdits";

export interface PartLine { part: string; name: string; says: string; icon?: typeof Plus }

// The lines, in order; `line` draws one as the list draws every part.
export function useMirrorParts(): PartLine[] {
  const state = useMirrors();
  if (!state.body) return [];
  const node = listOf(state, NODE_PART);
  const lines: PartLine[] = [{ part: NODE_PART, name: "Every node", says: plural(node.length, "source") }];
  for (const project of listedProjects(state)) {
    const own = listOf(state, project).length;
    const stored = Boolean(storedOwn(state.body, project));
    lines.push({ part: project, name: project, says: own ? `${own} of its own` : stored ? "Removed when you save" : "Nothing of its own yet" });
  }
  lines.push({ part: NEW_PART, name: "A project's own list", says: "Its sources go first", icon: Plus });
  return lines;
}

export function MirrorParts({ line }: { line: (entry: PartLine, at: Place) => ReactNode }) {
  return <>{useMirrorParts().map((entry) => line(entry, { cat: "mirrors", part: entry.part }))}</>;
}
