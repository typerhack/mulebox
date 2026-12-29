// The hash of the decoy on a relay's VPS, for a relay added before it had one (design.md, A decoy on the VPS).
// A hash is no secret, but it takes the owner's code: a false one would silence the alarm while the page says that it is on.

import { useState } from "react";

import type { RelayRow } from "../../lib/relays";
import { setDecoy, type Refusal } from "../../state/remote";
import { Button } from "../../ui/Button";
import { CodeField, codeReady, Refused } from "./CodeField";
import { Command } from "./Command";
import { TextField } from "./TextField";

const HASH = /^[0-9a-f]{64}$/;

export function DecoyForm({ relay, onDone }: { relay: RelayRow; onDone: () => void }) {
  const [hash, setHash] = useState(""), [code, setCode] = useState("");
  const [busy, setBusy] = useState(false), [refused, setRefused] = useState<Refusal | null>(null);
  const has = Boolean(relay.decoy && !relay.decoy.lost), given = hash.trim(), wrong = given !== "" && !HASH.test(given);
  const go = async () => {
    setBusy(true);
    const said = await setDecoy(relay.id!, given, code);
    setBusy(false); setCode("");
    if (!said) return onDone();
    setRefused(said);
  };
  const ready = !busy && HASH.test(given) && codeReady(code);
  return (
    <form className="grid gap-3" aria-label={`Watch ${relay.name} for a break-in`} onSubmit={(event) => { event.preventDefault(); if (ready) void go(); }}>
      <p className="max-w-read text-sm text-ink-2">The relay&apos;s VPS holds a token that none of your machines has. If anybody uses it, you are told, as they
        most likely took it from there. No notice does not prove that nobody was in.</p>
      <p className="text-sm">On the VPS, upgrade mulebox and install the relay again, with the options you used the first time. It ends with the hash:</p>
      <Command text={`sudo mulebox relay install --name ${relay.host ?? "<its name>"}`} />
      <TextField label="Hash of the decoy" value={hash} onChange={setHash}
        hint={wrong ? "That is not it: 64 digits and letters from a to f, with nothing before them." : "64 digits and letters. It is no secret."} />
      {has && <p className="text-sm">This relay has a decoy already. Another hash takes its place, and its uses are counted anew.</p>}
      <CodeField value={code} onChange={setCode} disabled={busy} />
      <div className="flex flex-wrap gap-2"><Button type="submit" tone="primary" disabled={!ready}>{has ? "Replace it" : "Watch for a break-in"}</Button><Button tone="ghost" onClick={onDone}>Cancel</Button></div>
      <Refused text={refused?.message ?? null} />
    </form>
  );
}
