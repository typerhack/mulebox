// "Queue actions" in the header: everything at once (lib/menu.ts, queueGroups). Absent where
// this page has no controls. While machines are paused the button itself says so, in amber, until
// they take jobs again. `bare` is the phone header's: the icon alone, with no box.

import { CirclePause, SlidersHorizontal } from "lucide-react";

import { tokenStore } from "../../lib/api";
import { pausedWord, queueGroups } from "../../lib/menu";
import { useStore } from "../../lib/store";
import { useMachines, useQueue } from "../../state/live";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";
import { ActionMenu } from "../../ui/Menu";

export function QueueActions({ bare }: { bare?: boolean }) {
  const token = useStore(tokenStore);
  const snapshot = useQueue(), machines = useMachines();
  if (!token) return null;
  const held = pausedWord(machines), Icon = held ? CirclePause : SlidersHorizontal;
  const label = `${held ? `${held}: no new job starts there. ` : ""}Actions for every machine and every job`;
  return (
    <ActionMenu groups={queueGroups(snapshot, machines)} label={label}>
      <Button tone={bare ? "ghost" : "secondary"} title={label} aria-label={label}
        className={cx(bare ? "open:bg-surface-3 max-md:size-ctl-touch max-md:px-0" : "max-md:w-ctl-touch max-md:px-0",
          held && "border-warning bg-warning-soft")}>
        <Icon aria-hidden className={cx(bare ? "size-icon" : "size-icon-s", held && "text-warning")} /><span className="max-md:hidden">{held ?? "Queue actions"}</span>
      </Button>
    </ActionMenu>
  );
}
