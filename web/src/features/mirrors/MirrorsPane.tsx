// The Docker mirrors category of the Settings window (M16.17, the owner's pick: option B of
// docs/design-system/m16/mirrors.html). The lists stand under the category on the left, as nodes
// do under Nodes; the pane is one list, and that list is the order a job uses: a project's own
// sources on top, what follows from every node's list under them, locked. Under it the Add field,
// for a project "Remove this list", and the changes to that list. Every edit waits for the
// window's Save (state/mirrorEdits.ts); removing Docker Hub from every node's list asks first.

import { Layers } from "lucide-react";
import { useState } from "react";

import { tokenStore } from "../../lib/api";
import { HUB, NEW_PART, NODE_PART, orderOf, storedOwn, whoText } from "../../lib/mirrors";
import type { Place } from "../../lib/settingsCats";
import { useStore } from "../../lib/store";
import { changedMeanwhile, dropEdit, editList, listOf, listedProjects, startList, useMirrors } from "../../state/mirrorEdits";
import { Button } from "../../ui/Button";
import { AddSource } from "./AddSource";
import { MirrorChanges } from "./MirrorChanges";
import { SourceList } from "./SourceList";

const go = (part: string): Place => ({ cat: "mirrors", part });

function Alone() {
  return (
    <div className="mir-alone">
      <Layers aria-hidden className="mt-hair size-icon flex-none text-ink-2" />
      <span><b>Every node pulls from Docker Hub alone.</b> Add a mirror for when Docker Hub is slow or out of reach from a node. Jobs try the sources in the order of this list.</span>
    </div>
  );
}

function NewList({ onPick }: { onPick: (at: Place) => void }) {
  const state = useMirrors();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  const listed = listedProjects(state);
  const free = (state.body?.known ?? []).filter((name) => !listed.includes(name));
  const [chosen, setChosen] = useState("");
  const pick = chosen && free.includes(chosen) ? chosen : "";
  if (!free.length) {
    return <p className="text-sm text-ink-2">{state.body?.known.length ? "Every project that has sent a job has its own list already." : "No project has sent a job yet. A project shows here after its first job."} An agent in a project can also give it one with <code>mulebox mirrors add &lt;mirror&gt; --project</code>.</p>;
  }
  return (
    <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); if (pick) { startList(pick); onPick(go(pick)); } }}>
      <label className="grid min-w-0 gap-1 text-sm text-ink-2">
        Project
        <select value={pick} disabled={!can} onChange={(event) => setChosen(event.target.value)}
          className="h-ctl w-full max-w-col-m min-w-0 rounded-m border border-line-strong bg-surface-1 px-2 text-base text-ink-1 touch:h-ctl-touch">
          <option value="">Choose a project</option>
          {free.map((name) => <option key={name} value={name}>{name}</option>)}
        </select>
      </label>
      <Button type="submit" disabled={!pick || !can}>Give it its own list</Button>
    </form>
  );
}

export function MirrorsPane({ part, onPick }: { part: string; onPick: (at: Place) => void }) {
  const state = useMirrors();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  const { body, problem } = state;
  if (!body) return <p role={problem ? "alert" : "status"} className="text-ink-2">{problem ?? "Loading"}</p>;
  if (part === NEW_PART) return <NewList onPick={onPick} />;
  const node = part === NODE_PART;
  const own = listOf(state, part);
  const nodeList = listOf(state, NODE_PART);
  const inherited = node ? [] : orderOf(own, nodeList).slice(own.length);
  const projects = listedProjects(state);
  const removable = !node && own.length > 0;
  const last = body.changes.find((change) => change.project === (node ? null : part));
  const meanwhile = changedMeanwhile(state, part);
  const link = (name: string) => (
    <button key={name} type="button" className="font-medium text-ink-1 underline" onClick={() => onPick(go(name))}>{name}</button>
  );
  return (
    <div className="grid gap-4">
      {problem && <p role="alert" className="text-sm font-medium">{problem}</p>}
      {meanwhile && (
        <div role="alert" className="mir-alone">
          <span><b>Changed meanwhile{last ? ` by ${whoText(last).text}` : ""}.</b> Your changes started from the list as it was, so Save would be refused. Drop them to see the list as it is now, then make them again.</span>
          <Button className="flex-none" onClick={() => dropEdit(part)}>Drop my changes</Button>
        </div>
      )}
      <div className="grid gap-2">
        <SourceList key={part} part={part} own={own} inherited={inherited} can={can} onChange={(list) => editList(part, list)} />
        {can && <AddSource key={part} part={part} own={own} onAdd={(source) => editList(part, [...own, source])} />}
        {node && nodeList.length === 1 && nodeList[0] === HUB && <Alone />}
      </div>
      {node && (
        <p className="text-sm text-ink-2">
          {projects.length
            ? <>Their own list goes first for {projects.map((name, i) => <span key={name}>{i ? (i === projects.length - 1 ? " and " : ", ") : ""}{link(name)}</span>)}.</>
            : "No project has its own list. Give one its own under Docker mirrors on the left; its sources then go before these."}
        </p>
      )}
      {removable && can && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <Button onClick={() => editList(part, [])}>Remove this list</Button>
          <span className="text-sm text-ink-2">{part} then uses every node's list.</span>
        </div>
      )}
      {!node && !removable && storedOwn(body, part) && <p className="text-sm text-ink-2">The list goes once you save; {part} then uses every node's list.</p>}
      <section className="grid gap-2" aria-label="Changes to this list">
        <h4 className="text-sm font-semibold text-ink-2">Changes to this list</h4>
        <MirrorChanges project={node ? null : part} changes={body.changes} now={body.now} />
      </section>
    </div>
  );
}
