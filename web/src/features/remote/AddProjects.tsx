// "Add a project" in a device's open row on the Remote access page (M27.10 part 2, page B): the
// node's projects not yet on the device's list, newest first, with checkboxes; one code adds all
// that are ticked, and the gateway's refusal is said here in its words. The code is sent once and
// cleared after every try.

import { Plus } from "lucide-react";
import { useState } from "react";

import { ago, plural } from "../../lib/format";
import type { KnownProject } from "../../lib/remote";
import { setProjects } from "../../state/remote";
import { Button } from "../../ui/Button";
import { CodeField, Refused, codeReady } from "./CodeField";

interface Props { device: string; projects: string[]; left: KnownProject[]; now: number; onDone: () => void }

export function AddProjects({ device, projects, left, now, onDone }: Props) {
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const flip = (name: string) => {
    const next = new Set(ticked);
    if (!next.delete(name)) next.add(name);
    setTicked(next);
  };
  const add = async () => {
    setBusy(true);
    const refused = await setProjects(device, [...projects, ...left.map((k) => k.name).filter((n) => ticked.has(n))],
      codeReady(code) ? code : "");
    setBusy(false);
    setCode("");
    setProblem(refused);
    if (!refused) onDone();
  };
  return (
    <div className="rl-ask" role="group" aria-label={`Add a project to ${device}`}>
      <p className="text-sm"><b className="font-semibold">Add a project to {device}.</b>{" "}
        <span className="text-ink-2">The node's projects, newest first. One code adds all you tick.</span></p>
      {left.length ? (
        <div className="rl-picks">
          {left.map((project) => (
            <label key={project.name} className="tick-row">
              <input type="checkbox" checked={ticked.has(project.name)} disabled={busy} onChange={() => flip(project.name)} />
              <span className="min-w-0 text-sm"><code className="font-mono font-medium wrap-anywhere">{project.name}</code>{" "}
                <span className="text-ink-2">{project.last_run ? `ran ${ago(project.last_run, now)}` : "no run yet"}</span></span>
            </label>
          ))}
        </div>
      ) : <p className="text-sm text-ink-2">Every project the node knows is on its list already.</p>}
      <div className="flex flex-wrap items-center gap-2">
        {left.length > 0 && <CodeField value={code} onChange={setCode} disabled={busy} />}
        {left.length > 0 && (
          <Button tone="primary" disabled={busy || !ticked.size} onClick={() => void add()}>
            <Plus aria-hidden className="size-icon-s" />Add {plural(Math.max(ticked.size, 1), "project")}
          </Button>
        )}
        <Button disabled={busy} onClick={onDone}>Not now</Button>
      </div>
      <Refused text={problem} />
    </div>
  );
}
