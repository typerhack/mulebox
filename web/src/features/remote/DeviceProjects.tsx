// "Projects it may use from away", in a device's open row on the Remote access page (M27.10 part
// 2, page B): each project with its "Compose from away" switch and an X that takes it off, then
// "Add a project". Taking off and switching compose off lower exposure and ask nothing; turning
// compose on and adding projects ask the owner's code inline, where the action is. The gateway
// judges, and its refusal is said there in its words. With the dashboard's controls off the list
// is shown with the command that adds a project.

import { Folder, Plus, X } from "lucide-react";
import { useId, useState } from "react";

import { ago } from "../../lib/format";
import type { Device, KnownProject } from "../../lib/remote";
import { setCompose, setProjects } from "../../state/remote";
import { Button, IconButton } from "../../ui/Button";
import { Switch } from "../../ui/Switch";
import { AddProjects } from "./AddProjects";
import { CodeField, Refused, codeReady } from "./CodeField";
import { Command } from "./Command";

interface Props { device: Device; known: KnownProject[]; can: boolean; now: number; node?: boolean }  // node: in another place, which runs them

function ComposeAsk({ device, project, compose, onDone }: { device: string; project: string; compose: string[]; onDone: () => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const allow = async () => {
    setBusy(true);
    const refused = await setCompose(device, [...compose, project], codeReady(code) ? code : "");
    setBusy(false);
    setCode("");
    setProblem(refused);
    if (!refused) onDone();
  };
  return (
    <div className="rl-ask" role="group" aria-label={`Compose jobs of ${project} from away`}>
      <p className="text-sm"><b className="font-semibold">Let {device} run compose jobs of {project} from away?</b>{" "}
        <span className="text-ink-2">They run walled, with no way into the home network. It asks a code from your authenticator app.</span></p>
      <div className="flex flex-wrap items-center gap-2">
        <CodeField value={code} onChange={setCode} disabled={busy} />
        <Button tone="primary" disabled={busy} onClick={() => void allow()}>Allow compose</Button>
        <Button disabled={busy} onClick={onDone}>Not now</Button>
      </div>
      <Refused text={problem} />
    </div>
  );
}

function Line({ device, project, ran, can, node }: { device: Device; project: string; ran: string | null; can: boolean; node?: boolean }) {
  const label = useId();
  const compose = device.compose ?? [], on = compose.includes(project);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const lower = async (go: () => Promise<string | null>) => {
    setBusy(true);
    setProblem(await go());
    setBusy(false);
  };
  const flip = (next: boolean) => {
    setProblem(null);
    if (next) setAsking(!asking);
    else void lower(() => setCompose(device.name, compose.filter((name) => name !== project)));
  };
  return (
    <li className="grid gap-1">
      <div className="rl-proj">
        <span className="inline-flex min-w-0 items-center gap-2">
          <Folder aria-hidden className="size-icon-s flex-none text-ink-2" /><code className="truncate font-mono">{project}</code>
          {ran && <span className="truncate text-sm text-ink-2">{ran}</span>}
        </span>
        {can ? (
          <span className="inline-flex items-center gap-2">
            {!node && <span id={label} className="text-sm text-ink-2">Compose from away</span>}
            {!node && <Switch checked={on} onChange={flip} labelledBy={label} disabled={busy} />}
            <IconButton small label={`Take ${project} off ${device.name}'s list`} tip="Take off the list. Asks no code" disabled={busy}
              onClick={() => void lower(() => setProjects(device.name, (device.projects ?? []).filter((name) => name !== project)))}>
              <X aria-hidden className="size-icon-s" />
            </IconButton>
          </span>
        ) : on ? <span className="text-sm text-ink-2">compose from away</span> : <span />}
      </div>
      {asking && !on && <ComposeAsk device={device.name} project={project} compose={compose} onDone={() => setAsking(false)} />}
      <Refused text={problem} />
    </li>
  );
}

export function DeviceProjects({ device, known, can, now, node }: Props) {
  const [adding, setAdding] = useState(false);
  const projects = device.projects ?? [];
  const ranOf = (name: string) => {
    const at = known.find((k) => k.name === name)?.last_run;
    return at ? `ran ${ago(at, now)}` : null;
  };
  const left = known.filter((k) => !projects.includes(k.name));
  return (
    <div className="grid content-start gap-1">
      <h4 className="text-sm font-semibold">{node ? "Projects it may run" : "Projects it may use from away"}</h4>
      {projects.length ? <ul className="rl">{projects.map((name) => <Line key={name} device={device} project={name} ran={ranOf(name)} can={can} node={node} />)}</ul>
        : <p className="text-sm text-ink-2">{node ? "None yet, so no job goes there." : "None yet. A job from away is refused until its project is on this list."}</p>}
      {can ? (
        adding ? <AddProjects device={device.name} projects={projects} left={left} now={now} onDone={() => setAdding(false)} />
          : <p className="pt-1"><Button onClick={() => setAdding(true)} aria-expanded={adding}><Plus aria-hidden className="size-icon-s" />Add a project</Button></p>
      ) : (
        <>
          <p className="text-sm text-ink-2">One is added with a code from your authenticator app:</p>
          <Command text={`mulebox remote projects --device ${device.name} --add <project>`} />
        </>
      )}
    </div>
  );
}
