// Retire from a page that has no room under its rows for the confirmation (Usage, History): the
// same RetireConfirm in a window, opened with `askRetire` (state/retired.ts). What it did is said
// in a toast and under Done lately.

import { Archive } from "lucide-react";
import { useMemo } from "react";

import { useStore } from "../../lib/store";
import { closeRetire, retireAskStore } from "../../state/retired";
import { Window } from "../../ui/Window";
import { RetireConfirm } from "./RetireConfirm";

export function RetireWindowHost() {
  const asking = useStore(retireAskStore);
  const opener = useMemo(() => ({ current: asking?.opener ?? null }), [asking]);
  if (!asking) return null;
  return (
    <Window title={`Retire ${asking.project}`} icon={<Archive aria-hidden className="size-icon" />} opener={opener} onClose={closeRetire}>
      <RetireConfirm plain project={asking.project} onCancel={closeRetire}
        onDone={closeRetire} />
    </Window>
  );
}
