// The Logo category of Settings (M31.6): the marks to pick from, for every browser at once. A
// category of its own, as it is neither this browser's nor part of Save.

import { useStore } from "../../lib/store";
import { tokenStore } from "../../lib/api";
import { logoOf } from "../../lib/logos";
import { useLogo } from "../../lib/prefs";
import { useNodeLogo } from "../../state/logo";
import { LogoPicks } from "./LogoPicks";

export function LogoPane() {
  const { at, problem } = useNodeLogo(), logo = useLogo(), token = useStore(tokenStore);
  return (
    <>
      {problem && <p role="alert" className="font-medium">The logo stays {logoOf(logo).name}. {problem}</p>}
      {at === null && token !== null && (
        <p className="text-sm text-ink-2">Nobody picked one for everyone yet, so each browser shows its own. Press one, also the one in use here, to give it to all.</p>
      )}
      <LogoPicks readOnly={token === null} />
    </>
  );
}
