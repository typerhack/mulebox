// A mulebox mark (lib/logos.ts), drawn inline so the theme colours it: the viewer's chosen one
// unless a `logo` is given. Its size comes from the class, as a font size does for an icon.

import { useId } from "react";

import { logoOf, type LogoKey } from "../lib/logos";
import { useLogo } from "../lib/prefs";
import { cx } from "./cx";

interface Props {
  logo?: LogoKey;
  tab?: boolean;        // the tab icon's drawing, for 16 to 48 px
  label?: string;       // its accessible name; with none, it is decoration
  className?: string;
}

export function Logo({ logo, tab, label, className }: Props) {
  const chosen = useLogo();
  const id = `logo${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const drawing = logoOf(logo ?? chosen)[tab ? "favicon" : "mark"].replaceAll("{id}", id);
  return (
    <svg viewBox="0 0 32 32" className={cx("logo", className)} {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
      dangerouslySetInnerHTML={{ __html: drawing }} />
  );
}
