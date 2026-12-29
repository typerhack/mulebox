// Which machine uses which relay (M36.4; docs/design-system/m36/relay-on.html, part 5): its own, tried first, and a
// backup taken by itself when that one does not answer. Under the list of relays for every machine, and for one
// on the Devices tab. A relay that is on lets the machine in at once, so the gateway may ask the owner's code; taking
// one away asks none.

import { Laptop, LoaderCircle, Server, X } from "lucide-react";
import { useState } from "react";

import { picked, unheard, type Relay } from "../../lib/relays";
import { sortDevices, type Device, type RemoteBody } from "../../lib/remote";
import { setDeviceRelays } from "../../state/remote";
import { IconButton } from "../../ui/Button";
import { FilterSelect } from "../../ui/FilterSelect";
import { CodeAsk } from "./CodeAsk";
import { Refused } from "./CodeField";

export function RelayPick({ device, relays, can }: { device: Device; relays: Relay[]; can: boolean }) {
  const [asking, setAsking] = useState<string[] | null>(null), [busy, setBusy] = useState(false), [problem, setProblem] = useState<string | null>(null);
  const uses = (device.relays ?? []).filter((id) => relays.some((one) => one.id === id)), [own = "", backup = ""] = asking ?? uses;
  const name = (id: string) => relays.find((one) => one.id === id)?.name ?? id, waits = unheard(device, relays);
  const adds = relays.filter((one) => asking?.includes(one.id) && !uses.includes(one.id));
  const send = async (set: string[], code: string) => {
    const refused = await setDeviceRelays(device.name, set, code, Object.fromEntries(relays.flatMap((one) => (set.includes(one.id) && one.url ? [[one.id, one.url]] : []))));
    if (refused?.error === "remote.code_needed" && !code) { setAsking(set); return null; }
    if (!refused) setAsking(null);
    return refused?.message ?? null;
  };
  const pick = async (which: "own" | "backup", id: string) => {
    setBusy(true); setProblem(null);
    setProblem(await send(picked(uses, which, id), ""));
    setBusy(false);
  };
  if (!can) return <p className="text-sm">{own ? `Relay ${name(own)}${backup ? `, backup ${name(backup)}` : ", no backup"}` : "No relay"}</p>;
  return (
    <div className="grid gap-2">
      <fieldset className="rly-picks" disabled={busy || asking !== null} aria-label={`The relays of ${device.name}`}>
        <FilterSelect plain title="Relay" everything={own ? "" : "None"} value={own} options={relays.map((one) => [one.id, one.name])} onChange={(id) => { if (id) void pick("own", id); }} />
        <FilterSelect plain title="Backup" everything="None" value={backup} options={relays.filter((one) => one.id !== own).map((one) => [one.id, one.name])} onChange={(id) => void pick("backup", id)} />
        {busy && <LoaderCircle aria-label="Saving" className="mb-2 size-icon animate-spin self-end text-running motion-reduce:animate-none" />}
      </fieldset>
      {asking && (
        <CodeAsk code title={`Let ${device.name} in through ${adds.map((one) => one.name).join(" and ")}?`} means={<>{adds.map((one) => <span key={one.id}>{one.name} is {one.host && one.host !== one.name && <>at <span className="font-mono text-ink-1">{one.host}</span> and </>}on, so this machine can come in through it at once. </span>)}</>}
          action="Give it" go={(code) => send(asking, code)} onKeep={() => setAsking(null)} />
      )}
      {!asking && waits.length > 0 && <p className="text-sm text-ink-2">It has not heard of {waits.map((one) => one.name).join(" and ")} yet: it asks by itself within a day, or at once with <code className="font-mono text-ink-1">mulebox remote status</code>.</p>}
      <Refused text={problem} />
    </div>
  );
}

export function WhoUses({ body, relays, can, onClose }: { body: RemoteBody; relays: Relay[]; can: boolean; onClose: () => void }) {
  const machines = [...sortDevices(body.nodes ?? []).trusted.map((device) => ({ device, node: true })), ...sortDevices(body.devices ?? []).trusted.map((device) => ({ device, node: false }))];
  return (
    <section className="rly-in grid gap-3" aria-label="Who uses which">
      <header className="flex items-start justify-between gap-2">
        <div className="grid max-w-read gap-1"><h3 className="font-semibold">Who uses which</h3>
          <p className="text-sm text-ink-2">At home every machine uses your own network. Away it tries its relay, and its backup when that one does not answer.</p></div>
        <IconButton small label="Close who uses which" onClick={onClose}><X aria-hidden className="size-icon-s" /></IconButton>
      </header>
      {!machines.length && <p className="text-sm text-ink-2">No dev machine or node in another place is paired.</p>}
      <ul className="rly-who">
        {machines.map(({ device, node }) => {
          const Icon = node ? Server : Laptop;
          return (
            <li key={`${node}-${device.name}`}>
              <span className="flex min-w-0 items-start gap-2"><Icon aria-hidden className="mt-hair size-icon-s flex-none text-ink-2" />
                <span className="grid min-w-0"><b className="font-semibold wrap-anywhere">{device.name}</b><small className="text-sm text-ink-2">{node ? "Node in another place" : "Dev machine"}</small></span></span>
              <RelayPick device={device} relays={relays} can={can} />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
