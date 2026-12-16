// "GitHub CI", beside Order on the Jobs box's tab row: a shortcut into the Settings window, at
// GitHub CI (features/settings/). The focus comes back to it when the window closes.

import { Workflow } from "lucide-react";

import { Button } from "../../ui/Button";
import { useOpener } from "../settings/useOpener";

export function GateButton() {
  const { ref, expanded, open } = useOpener({ cat: "ci" });
  return (
    <Button ref={ref} aria-haspopup="dialog" aria-expanded={expanded} onClick={open}>
      <Workflow aria-hidden className="size-icon-s" />GitHub CI
    </Button>
  );
}
