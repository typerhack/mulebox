// The logos to pick from (docs/design-system/logo/), in the Settings window's Logo: the five marks,
// each at its tab sizes and beside the name, to pick the one every browser shows in the header and
// the tab. A pick applies at once (state/logo.ts). E, Mule head, is the default.

import { Check } from "lucide-react";

import { DEFAULT_LOGO, LOGOS } from "../../lib/logos";
import { useLogo } from "../../lib/prefs";
import { nodeLogoStore, pickLogo } from "../../state/logo";
import { Logo } from "../../ui/Logo";

export function LogoPicks({ readOnly = false }: { readOnly?: boolean }) {
  const chosen = useLogo();
  return (
    <div role="radiogroup" aria-label="Logo" className="logo-picks">
      {LOGOS.map((logo) => {
        const on = logo.key === chosen;
        return (
          <label key={logo.key} className="logo-pick">
            <input type="radio" name="logo" value={logo.key} checked={on} disabled={readOnly} onChange={() => void pickLogo(logo.key)}
              onClick={() => { if (on && nodeLogoStore.get().at === null) void pickLogo(logo.key); }} className="sr-only" />
            <span className="logo-plate"><Logo logo={logo.key} /></span>
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="font-semibold">{logo.name}</span>
              {logo.key === DEFAULT_LOGO && <span className="text-sm text-ink-2">default</span>}
              {on && (
                <span className="ml-auto inline-flex items-center gap-1 text-sm font-medium">
                  <Check aria-hidden className="size-icon-s text-accent" />In use
                </span>
              )}
            </span>
            <span className="text-sm text-ink-2">{logo.idea}</span>
            <span className="logo-sizes" aria-hidden>
              <Logo logo={logo.key} tab className="s16" />
              <Logo logo={logo.key} tab className="s32" />
              <Logo logo={logo.key} tab className="s48" />
              <span className="brand inline-flex items-center gap-1 font-semibold tracking-tight">
                <Logo logo={logo.key} />mulebox
              </span>
            </span>
          </label>
        );
      })}
    </div>
  );
}
