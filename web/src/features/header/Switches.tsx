// The theme switch (system, light, dark), the meter style switch (auto, gauge, rainbow) and the
// way to the Logo page. Each shows the current choice; all are remembered per browser.

import { Contrast, Gauge, Monitor, Moon, Rainbow, Sun } from "lucide-react";

import { logoOf } from "../../lib/logos";
import { METER_MODES, THEME_MODES, next, setMeters, setTheme, useLogo, useLook } from "../../lib/prefs";
import { go } from "../../lib/router";
import { IconButton } from "../../ui/Button";
import { Logo } from "../../ui/Logo";

const THEME_ICON = { system: Monitor, light: Sun, dark: Moon };
const METER_ICON = { auto: Contrast, gauge: Gauge, rainbow: Rainbow };
const METER_SAYS = {
  auto: "auto (Rainbow in light, Gauge in dark)", gauge: "Gauge, one solid fill",
  rainbow: "Rainbow, coloured by load",
};

export function ThemeSwitch() {
  const { mode } = useLook();
  const Icon = THEME_ICON[mode], to = next(THEME_MODES, mode);
  return (
    <IconButton label={`Theme: ${mode}. Switch to ${to}`} onClick={() => setTheme(to)}>
      <Icon aria-hidden className="size-icon" />
    </IconButton>
  );
}

export function MeterSwitch() {
  const { meters } = useLook();
  const Icon = METER_ICON[meters], to = next(METER_MODES, meters);
  return (
    <IconButton label={`Meters: ${METER_SAYS[meters]}. Switch to ${to}`} onClick={() => setMeters(to)}>
      <Icon aria-hidden className="size-icon" />
    </IconButton>
  );
}

// Left out of a narrow header, where one more button would push the controls onto a line of
// their own; the Logo page is a choice made once, on a wider screen.
export function LogoSwitch() {
  const logo = useLogo();
  return (
    <IconButton label={`Logo: ${logoOf(logo).name}. Choose another`} onClick={() => go("#/logo")} className="max-md:hidden">
      <Logo tab className="size-icon" />
    </IconButton>
  );
}
