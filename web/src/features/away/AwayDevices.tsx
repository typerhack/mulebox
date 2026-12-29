// The Devices tab away from home (M36): this dev machine first, with its projects and their switches, then the
// owner's other dev machines by name, so that a lost one can be revoked. Each change is one project
// and one code. A project taken off stays in the list while the page is open, to turn it on again.

import { Laptop, Plus, ShieldOff } from "lucide-react";
import { useId, useState } from "react";

import { byName, mayWords } from "../../lib/deviceProjects";
import { ago, day } from "../../lib/format";
import type { AwayChange, AwayRemote } from "../../lib/remoteAway";
import { changeAway } from "../../state/remoteAway";
import { Button } from "../../ui/Button";
import { CodeAsk } from "../remote/CodeAsk";
import { DeviceList, PaneHead } from "../remote/DeviceList";
import { Key, Trust } from "../remote/Devices";
import { ProjectList } from "../remote/ProjectList";

function AddByName({ device, had, onDone }: { device: string; had: string[]; onDone: () => void }) {
  const id = useId(), [name, setName] = useState("");
  const project = name.trim();
  return (
    <CodeAsk code title={`Add a project to ${device}.`} means="Its name as .mulebox.yml has it. Compose jobs of it are allowed apart."
      ready={Boolean(project) && !had.includes(project)} action={<><Plus aria-hidden className="size-icon-s" />Add</>}
      go={(code) => changeAway("project_add", { project }, code)} onDone={onDone} onKeep={onDone}>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={id} className="text-sm text-ink-2">Project</label>
        <input id={id} type="text" value={name} maxLength={200} autoComplete="off" autoCapitalize="none" spellCheck={false} placeholder="example-app"
          onChange={(event) => setName(event.target.value)}
          className="h-ctl w-full max-w-col-l min-w-0 rounded-m border border-line-strong bg-surface-1 px-2 text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
        {had.includes(project) && <span className="text-sm text-ink-2">It is on the list already.</span>}
      </div>
    </CodeAsk>
  );
}

function Mine({ body, now }: { body: AwayRemote; now: number }) {
  const { device } = body, mine = device.projects ?? [], compose = device.compose ?? [];
  const [seen, setSeen] = useState(mine), [ask, setAsk] = useState<"add" | "revoke" | null>(null);
  const may = (change: AwayChange) => body.may.includes(change);
  const names = [...new Set([...seen, ...mine])].sort(byName);
  const rows = names.map((name) => ({ name, on: mine.includes(name), compose: compose.includes(name), at: null, says: "" }));
  const off = async (project: string) => { setSeen(names); return changeAway("project_off", { project }); };
  return (
    <>
      <PaneHead icon={Laptop} name={device.name}
        facts={<><span>This dev machine</span><Trust device={device} now={now} />{device.paired_at && <span>Paired {day(device.paired_at, now)} at home</span>}<Key device={device} /></>}>
        {may("revoke_self") && ask !== "revoke" && <Button tone="danger" onClick={() => setAsk("revoke")}><ShieldOff aria-hidden className="size-icon-s" />Revoke this machine</Button>}
      </PaneHead>
      {ask === "revoke" && (
        <CodeAsk danger title={`Revoke ${device.name}, the machine you are on?`} keep="Keep it" onKeep={() => setAsk(null)} go={() => changeAway("revoke_self")}
          means="It is cut off at once, and this page with it. It can be paired again only at home."
          action={<><ShieldOff aria-hidden className="size-icon-s" />Revoke it now</>} />
      )}
      {rows.length ? (
        <ProjectList device={device.name} rows={rows}
          use={{ on: may("project_add") ? ([project], code) => changeAway("project_add", { project }, code) : undefined, off: may("project_off") ? off : undefined }}
          compose={{ on: may("compose_on") ? ([project], code) => changeAway("compose_on", { project }, code) : undefined,
                     off: may("compose_off") ? (project) => changeAway("compose_off", { project }) : undefined }} />
      ) : <p className="text-sm text-ink-2">No project yet. A job from away is refused until its project is on this list.</p>}
      {may("project_add") ? (ask === "add" ? <AddByName device={device.name} had={mine} onDone={() => setAsk(null)} />
        : <p><Button onClick={() => setAsk("add")}><Plus aria-hidden className="size-icon-s" />Add a project</Button></p>)
        : <p className="text-sm text-ink-2">Allowing more takes a code from an authenticator app, which is set up at home.</p>}
    </>
  );
}

// Another dev machine: its name and last use alone, and Revoke, for one that is lost.
function Other({ name, used, may, now }: { name: string; used?: number | null; may: boolean; now: number }) {
  const [asking, setAsking] = useState(false);
  return (
    <>
      <PaneHead icon={Laptop} name={name} facts={<span>Last used {ago(used, now)}. Its projects and key are shown only at home.</span>}>
        {may && !asking && <Button tone="danger" onClick={() => setAsking(true)}><ShieldOff aria-hidden className="size-icon-s" />Revoke</Button>}
      </PaneHead>
      {asking && (
        <CodeAsk danger code title={`Revoke ${name}?`} keep="Keep device" onKeep={() => setAsking(false)}
          go={(code) => changeAway("revoke", { device: name }, code)}
          means="It is refused at once: its sessions close and what it uploads stops. It can be paired again only at home."
          action={<><ShieldOff aria-hidden className="size-icon-s" />Revoke now</>} />
      )}
    </>
  );
}

export function AwayDevices({ body, now }: { body: AwayRemote; now: number }) {
  return (
    <DeviceList items={[
      { id: "mine", icon: Laptop, name: body.device.name, lines: ["This dev machine", mayWords(body.device)], pane: () => <Mine body={body} now={now} /> },
      ...body.others.map(({ name, last_used }) => ({
        id: `other-${name}`, icon: Laptop, name, lines: [`Last used ${ago(last_used, now)}`],
        pane: () => <Other name={name} used={last_used} may={body.may.includes("revoke")} now={now} /> })),
    ]} />
  );
}
