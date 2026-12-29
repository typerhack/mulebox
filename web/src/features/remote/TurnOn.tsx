// Turning a relay on from the node's dashboard, in the row it belongs to (M36.2; option B of
// docs/design-system/m36/relay-on.html): how long, the owner's code, then the steps. The relay is asked
// first, so a code is never spent on one that is off. With `adding`, its address and home token
// come before; the token is sent once and cleared.

import { Infinity as Always, OctagonAlert, Power } from "lucide-react";
import { useState } from "react";

import { hostOf } from "../../lib/remote";
import type { Pick } from "../../lib/howLong";
import { RELAY_SILENT } from "../../lib/relayRow";
import { probeRelay, setRelay, turnRemoteOn, type Refusal } from "../../state/remote";
import { Button } from "../../ui/Button";
import { WithCode } from "../../ui/Code";
import { CodeInput } from "../password/Fields";
import { codeReady } from "./CodeField";
import { Command } from "./Command";
import { HowLong, useHowLong } from "./HowLong";
import { Note } from "./Note";
import { Steps } from "./Steps";
import { TextField } from "./TextField";

const PICKS: Pick[] = ["3h", "5h", "12h", "own", "always"];
const CODES = new Set(["remote.code_wrong", "remote.code_locked", "remote.code_needed"]);
type At = "form" | "asking" | "opening";
interface Props { host: string | null; node: string; now: number; first?: Pick; adding?: boolean; on?: boolean; onDone: () => void }

export const AlwaysMeans = ({ node }: { node: string }) => (
  <p className="text-ink-2"><b className="font-semibold text-ink-1">Always connected.</b> {node} keeps its line to the relay open, after a restart too, until
    you turn it off here or on a dev machine. A dev machine you paired can then reach {node} at any time. It tries your home network first and uses the relay only when {node} does
    not answer there. Nobody else gets in, and the relay can read nothing that passes. The relay itself is stopped only from a dev machine or over ssh to its VPS.</p>
);

export function TurnOn({ host, node, now, first = "3h", adding, on, onDone }: Props) {
  const how = useHowLong(first);
  const [at, setAt] = useState<At>("form"), [code, setCode] = useState("");
  const [url, setUrl] = useState(""), [token, setToken] = useState("");
  const [refused, setRefused] = useState<Refusal | null>(null), [silent, setSilent] = useState<Refusal | null>(null);
  const name = adding ? hostOf(url.trim()) || "the relay" : host ?? "the relay", busy = at !== "form";
  const ready = Boolean(how.length) && codeReady(code) && (!adding || Boolean(url.trim() && token.trim()));

  const go = async (anyway = false) => {
    if (busy || !ready || !how.length) return;
    setRefused(null); setSilent(null);
    if (!adding && !on && !anyway) {
      setAt("asking");
      const said = await probeRelay();
      if (said) { setAt("form"); return RELAY_SILENT.has(said.error) ? setSilent(said) : setRefused(said); }
    }
    setAt("opening");
    const said = adding ? await setRelay(url.trim(), token.trim(), how.length, code) : await turnRemoteOn(how.length, code, anyway);
    setCode(""); setAt("form");
    if (!said) { setToken(""); return onDone(); }
    setRefused(said);
  };
  if (busy) {
    const asked = at === "opening";
    return (
      <div className="grid gap-3">
        <Steps steps={[...(adding || on ? [] : [{ word: `Relay at ${name} answers`, state: asked ? "done" as const : "now" as const }]),
                       { word: adding ? `Code checked, and ${name} takes the token` : `Code checked, and ${node} connects to the relay`, state: asked ? "now" : "later" }]} />
        <p className="text-sm text-ink-2">Usually a few seconds, 20 at most. Leaving this page does not stop it.</p>
      </div>
    );
  }
  const wrong = refused && CODES.has(refused.error) ? refused.message : null;
  return (
    <form className="grid gap-3" aria-label={adding ? "Add a relay" : `Turn on remote access through ${name}`} onSubmit={(event) => { event.preventDefault(); void go(); }}>
      {adding && <>
        <TextField label="Its address" value={url} onChange={setUrl} hint="The name the relay answers at, such as m.example.com." />
        <TextField label="Home token" value={token} onChange={setToken} secret
          hint="Shown once on the VPS when the relay was installed; `sudo mulebox relay home add home --replace` there gives a new one. It stays on the node and is not shown again." />
      </>}
      <HowLong how={how} picks={PICKS} now={now} always={<AlwaysMeans node={node} />} />
      {silent && (
        <Note tone="stop" Icon={OctagonAlert}>
          <p><b className="font-semibold">{silent.error === "remote.relay_off" ? `The relay at ${name} is off, or no longer knows this node.` : `The relay at ${name} cannot be reached.`}</b> Nothing was turned on and no code was used. {node} cannot
            start it; a dev machine can, on its own page:</p>
          <Command text="mulebox dashboard open --relay" />
          <p>Then try again, or turn it on anyway: {node} connects once the relay runs.</p>
          <Button onClick={() => void go(true)} disabled={!ready}>Turn on anyway</Button>
        </Note>
      )}
      {refused && !wrong && (
        <Note tone="stop" Icon={OctagonAlert}>
          <p><b className="font-semibold">{adding ? "The relay was not added and nothing was turned on." : on ? "Nothing was changed." : "Nothing was turned on."}</b> <WithCode text={refused.message} /></p>
          {RELAY_SILENT.has(refused.error) && <Command text="mulebox dashboard open --relay" />}
        </Note>
      )}
      <CodeInput value={code} onChange={setCode} error={wrong && `${wrong}. ${on ? "Nothing was changed." : "Nothing was turned on."}`} hint="Six digits. It proves that you are the owner." />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" tone="primary" disabled={!ready}>{how.pick === "always" ? <Always aria-hidden className="size-icon-s" /> : <Power aria-hidden className="size-icon-s" />}{adding ? "Add and turn on" : silent ? "Try again" : on ? "Change it" : "Turn on"}</Button>
        <Button tone="ghost" onClick={onDone}>Cancel</Button>
      </div>
    </form>
  );
}
