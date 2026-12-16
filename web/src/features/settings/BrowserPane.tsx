// This browser, in the Settings window: how the dashboard looks to the viewer (lib/prefs.ts),
// applied at once and kept in this browser only, never with Save: the theme, the meter style,
// the CPU box's view and the logo. The header keeps Meters and Theme as one press each, and the
// CPU box its own switch; they show the same choices.

import { useId, type ReactNode } from "react";

import { logoOf } from "../../lib/logos";
import { METER_MODES, THEME_MODES, setMeters, setTheme, useLogo, useLook } from "../../lib/prefs";
import { Segmented } from "../../ui/Segmented";
import { LogoPicks } from "../logo/LogoPicks";
import { setCpuView, useCpuView, type CpuView } from "../top/CpuCores";

const word = (mode: string) => mode[0].toUpperCase() + mode.slice(1);
export const THEME_CHOICES = THEME_MODES.map((value) => ({ value, label: word(value) }));
export const METER_CHOICES = METER_MODES.map((value) => ({ value, label: word(value) }));
export const CPU_CHOICES: { value: CpuView; label: string }[] = [{ value: "details", label: "Details" }, { value: "compact", label: "Compact" }];
export const BROWSER_SAYS = {
  theme: "Follows the system, or fixed.",
  meters: "Gauge is one solid fill; Rainbow is coloured by load; Auto is Rainbow in light, Gauge in dark.",
  cpu: "A meter per core, or the busiest cores and one line for the rest.",
  logo: "The mark beside the name and on the browser's tab.",
};

function Line({ name, says, children }: { name: string; says: string; children: (labelledBy: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line py-3 last:border-b">
      <span className="grid min-w-0 flex-1 basis-col-m">
        <b id={id} className="font-semibold">{name}</b>
        <small className="text-sm text-ink-2">{says}</small>
      </span>
      {children(id)}
    </div>
  );
}

export function BrowserPane() {
  const { mode, meters } = useLook();
  const [cpu] = useCpuView();
  const logo = useLogo();
  return (
    <div className="grid gap-4">
      <div>
        <Line name="Theme" says={BROWSER_SAYS.theme}>
          {(id) => <Segmented small labelledBy={id} choices={THEME_CHOICES} value={mode} onChange={setTheme} />}
        </Line>
        <Line name="Meters" says={BROWSER_SAYS.meters}>
          {(id) => <Segmented small labelledBy={id} choices={METER_CHOICES} value={meters} onChange={setMeters} />}
        </Line>
        <Line name="CPU box" says={BROWSER_SAYS.cpu}>
          {(id) => <Segmented small labelledBy={id} choices={CPU_CHOICES} value={cpu} onChange={setCpuView} />}
        </Line>
      </div>
      <section aria-label="Logo" className="grid gap-2">
        <h4 className="font-semibold">Logo <span className="text-sm font-normal text-ink-2">{logoOf(logo).name} in use. {BROWSER_SAYS.logo}</span></h4>
        <LogoPicks />
      </section>
    </div>
  );
}
