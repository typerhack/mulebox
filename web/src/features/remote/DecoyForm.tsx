// The hash of the decoy on a relay's VPS, for a relay added before it had one (design.md, A decoy on the VPS).
// A hash is no secret. The code is asked only where the gateway wants it, to replace another.

import { useState } from "react";

import type { RelayRow } from "../../lib/relays";
import { setDecoy, type Refusal } from "../../state/remote";
import { Button } from "../../ui/Button";
import { CodeField, codeReady, Refused } from "./CodeField";
import { Command } from "./Command";
import { TextField } from "./TextField";

const HASH = /^[0-9a-f]{64}$/;

export function DecoyForm({ relay, onDone }: { relay: RelayRow; onDone: () => void }) {
  const [hash, setHash] = useState(""), [code, setCode] = useState(""), [asked, setAsked] = useState(false);
  const [busy, setBusy] = useState(false), [refused, setRefused] = useState<Refusal | null>(null);
  const given = hash.trim(), wrong = given !== "" && !HASH.test(given);
  const go = async () => {
    setBusy(true);
    const said = await setDecoy(relay.id!, given, code);
    setBusy(false); setCode("");
    if (!said) return onDone();
    const first = said.error === "remote.code_needed" && !asked;
    setAsked(asked || said.error === "remote.code_needed");
    setRefused(first ? null : said);
  };
  const ready = !busy && HASH.test(given) && (!asked || codeReady(code));
  return (
    <form className="grid gap-3" aria-label={`Watch ${relay.name} for a break-in`} onSubmit={(event) => { event.preventDefault(); if (ready) void go(); }}>
      <p className="max-w-read text-sm text-ink-2">The relay&apos;s VPS holds a token that none of your machines has. Whoever uses it took it from there, and you are told.
        No notice does not prove that nobody was in.</p>
      <p className="text-sm">On the VPS, upgrade mulebox and install the relay again, with the options you used the first time. It ends with the hash:</p>
      <Command text={`sudo mulebox relay install --name ${relay.host ?? "<its name>"}`} />
      <TextField label="Hash of the decoy" value={hash} onChange={setHash}
        hint={wrong ? "That is not it: 64 digits and letters from a to f, with nothing before them." : "64 digits and letters. It is no secret."} />
      {asked && <div className="grid gap-2"><p className="text-sm">This relay has another decoy already. Replacing it asks your code.</p><CodeField value={code} onChange={setCode} disabled={busy} /></div>}
      <div className="flex flex-wrap gap-2"><Button type="submit" tone="primary" disabled={!ready}>{asked ? "Replace it" : "Watch for a break-in"}</Button><Button tone="ghost" onClick={onDone}>Cancel</Button></div>
      <Refused text={refused?.message ?? null} />
    </form>
  );
}
