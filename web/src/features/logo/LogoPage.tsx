// The Logo page (`#/logo`; docs/design-system/logo/): the four marks side by side, each at its
// tab sizes and beside the name, to pick the one this browser shows in the header and the tab.
// C, Shoe gauge, is the default; the choice is kept per browser, like the theme.

import { Check } from "lucide-react";

import { DEFAULT_LOGO, LOGOS } from "../../lib/logos";
import { setLogo, useLogo } from "../../lib/prefs";
import { Logo } from "../../ui/Logo";
import { Panel } from "../../ui/Panel";

export function LogoPage() {
  const chosen = useLogo();
  return (
    <Panel strong title="Logo" label="Logo" note={`${LOGOS.find((logo) => logo.key === chosen)?.name} in use`}>
      <p className="mb-3 max-w-read text-ink-2">
        Pick the mark this browser shows in the header and on its tab. Shoe gauge is the default; the choice
        stays in this browser only, like the theme.
      </p>
      <div role="radiogroup" aria-label="Logo" className="logo-picks">
        {LOGOS.map((logo) => {
          const on = logo.key === chosen;
          return (
            <label key={logo.key} className="logo-pick">
              <input type="radio" name="logo" value={logo.key} checked={on} onChange={() => setLogo(logo.key)}
                className="sr-only" />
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
    </Panel>
  );
}
