// The limits for each device, on the Settings tab of the Remote access page (M27.10 part 2): a
// stepper per limit (the size of one upload in whole GB), then Save with the code field. The code
// is asked only when a number is raised from what is in force; the gateway still judges, and its
// refusal is said under Save. The code is sent once and cleared after every try. With the
// dashboard's controls off the limits are shown as numbers, with the command that changes them.

import { SlidersHorizontal } from "lucide-react";
import { useState } from "react";

import { bytes } from "../../lib/format";
import type { Limits } from "../../lib/remote";
import { LIMIT_SPECS, changeOf, raises, shown, type LimitKey } from "../../lib/remoteLimits";
import { setLimits } from "../../state/remote";
import { Button } from "../../ui/Button";
import { Stepper } from "../../ui/Stepper";
import { CodeField, Refused, codeReady } from "./CodeField";
import { Command } from "./Command";

export function LimitLines({ limits }: { limits: Limits }) {
  return (
    <>
      {LIMIT_SPECS.map(({ key, label }) => (
        <p key={key} className="rs-line"><span className="text-ink-2">{label.replace(", in GB", "")}</span>
          <span className="num font-medium">{key === "upload_bytes" ? bytes(limits.upload_bytes) : limits[key]}</span></p>
      ))}
    </>
  );
}

function ReadOnly({ limits }: { limits: Limits }) {
  return (
    <>
      <LimitLines limits={limits} />
      <div className="grid gap-1 text-sm text-ink-2">
        <p>Changed on the node; a higher number asks a code, a lower one none:</p>
        <Command text="mulebox remote-gateway limits --uploads 2" />
      </div>
    </>
  );
}

export function LimitsCard({ limits, can }: { limits: Limits | null; can: boolean }) {
  const [draft, setDraft] = useState<Partial<Record<LimitKey, number>>>({});
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const change = limits ? changeOf(limits, draft) : {};
  const changed = Object.keys(change).length > 0, needs = limits ? raises(limits, change) : false;
  const save = async () => {
    setBusy(true);
    const refused = await setLimits(change, codeReady(code) ? code : "");
    setBusy(false);
    setCode("");
    setProblem(refused);
    setSaved(!refused);
    if (!refused) setDraft({});
  };
  return (
    <section className="rs-card" aria-label="Limits, for each device">
      <h3 className="flex items-center gap-2 font-semibold"><SlidersHorizontal aria-hidden className="size-icon" />Limits, for each device</h3>
      <p className="text-sm text-ink-2">What one device may hold at once from away.</p>
      {!limits ? <p className="text-sm">The gateway did not say its limits.</p> : !can ? <ReadOnly limits={limits} /> : (
        <>
          <div className="grid gap-2">
            {LIMIT_SPECS.map(({ key, label, unit, units, max }) => (
              <div key={key} className="rs-line items-center">
                <span className="text-ink-2">{label}</span>
                <Stepper value={draft[key] ?? shown(limits, key)} min={1} max={max} label={label} unit={unit} units={units} disabled={busy}
                  onChange={(next) => { setDraft({ ...draft, [key]: next }); setSaved(false); setProblem(null); }} />
              </div>
            ))}
          </div>
          <div className="rs-save">
            <p className="text-sm text-ink-2">Raising a number asks a code from your authenticator app. Lowering asks none.</p>
            <div className="flex flex-wrap items-center gap-2">
              {needs && <CodeField value={code} onChange={setCode} disabled={busy} />}
              <Button tone="primary" disabled={!changed || busy} onClick={() => void save()}>Save</Button>
              {changed && <Button tone="ghost" disabled={busy} onClick={() => { setDraft({}); setCode(""); setProblem(null); }}>Undo changes</Button>}
            </div>
            <Refused text={problem} />
            {saved && !changed && <p role="status" className="text-sm text-ink-2">Saved. The limits hold for every device from now on.</p>}
          </div>
        </>
      )}
    </section>
  );
}
