// The Fresh data category of the Settings window (M16.23; docs/design-system/m16/data-fresh.html,
// option A, the owner's pick): what projects keep fresh, by project, under each entry one line per
// node that keeps a copy. The switch waits for the window's Save; Fetch now acts at once. The rest is
// the project's own, in its .mulebox.yml, and only read here.

import { Folder, Lock } from "lucide-react";

import { tokenStore } from "../../lib/api";
import { NAMES, counts, entriesOf, projectName, totalWords } from "../../lib/freshData";
import { useStore } from "../../lib/store";
import { offNow, useFresh, withAsked } from "../../state/freshEdits";
import { tickStore, useMachines } from "../../state/live";
import { CopyWords } from "../../ui/Copy";
import { FreshBox } from "./FreshBox";
import { StateIcon } from "./parts";

const TELL = "Keep the data our scans download fresh with mulebox. Read `mulebox guide data` first.";
const EXAMPLE = `data:
  trivy:
    fetch: trivy image --download-db-only --timeout 1h --cache-dir "$MULEBOX_DATA_DIR"
    every: 6h
    max_age: 3d`;

const Nothing = () => (
  <section aria-label="Nothing is kept fresh yet" className="fresh-empty">
    <h4 className="font-semibold">Nothing is kept fresh yet</h4>
    <p>Some scans and tests need data from the internet that changes by itself: a security scanner's list of vulnerabilities, virus signatures, a model. Without this, a run downloads it again whenever its copy is old, and fails when the download does.</p>
    <p>A project names such data in its <code>.mulebox.yml</code>. The node then fetches it between jobs, and every job and GitHub run there reads the node's copy.</p>
    <p>To set it up, say this to the agent that works on the project:</p>
    <div className="fresh-tell"><q>{TELL}</q><CopyWords text={TELL}>Copy</CopyWords></div>
    <p>What it will write, as an example:</p>
    <pre className="fresh-code">{EXAMPLE}</pre>
  </section>
);

export function FreshPane({ part }: { part?: string }) {
  useStore(tickStore);  // ages move on
  const now = Date.now() / 1000, state = useFresh(), panel = useMachines();
  const can = Boolean(useStore(tokenStore)) && !state.busy;
  if (!panel) return <p role="status" className="text-ink-2">Loading</p>;
  if (panel.machines.length && !panel.data_off?.length && panel.machines.every((machine) => !machine.fresh_data)) {
    return <p className="text-ink-2">No node has said what it keeps yet. A node says it from mulebox 1.204 on, with its first check-in.</p>;
  }
  const entries = entriesOf(withAsked(panel.machines, state.asked, now), offNow(state, panel.data_off), now, panel.data_off);
  if (!entries.length) return <Nothing />;
  const projects = [...new Set(entries.map((entry) => entry.project))];
  return (
    <div className="grid gap-5">
      <p className="fresh-sum">
        {counts(entries).map(([name, n]) => <span key={name}><StateIcon state={name} small quiet />{n} {NAMES[name]}</span>)}
        <span className="fresh-total">{totalWords(entries)}</span>
      </p>
      {projects.map((project) => {
        const mine = entries.filter((entry) => entry.project === project);
        return (
          <section key={project} aria-label={projectName(project)} className="grid gap-2">
            <h4 className="flex flex-wrap items-center gap-2 font-semibold">
              <Folder aria-hidden className="size-icon-s text-ink-2" />{projectName(project)}
              <span className="text-sm font-normal text-ink-2">{mine.length === 1 ? "1 entry" : `${mine.length} entries`}</span>
            </h4>
            {mine.map((entry) => <FreshBox key={entry.key} entry={entry} now={now} can={can} opened={entry.key === part} problems={state.problems} />)}
          </section>
        );
      })}
      <p className="flex items-start gap-2 text-sm text-ink-2">
        <Lock aria-hidden className="mt-hair size-icon-s flex-none" />
        <span>The command, how often and the oldest allowed are each project's own, in its <code className="font-mono">.mulebox.yml</code>. Retiring a project removes its data.</span>
      </p>
    </div>
  );
}
