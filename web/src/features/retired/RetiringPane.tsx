// The Retiring category of the Settings window (M33.4): whether an idle project retires by itself,
// after 15, 30 or 60 days with no finished job on any node (off by default), and whether a project
// with kept files may (they cannot be made again, so off by default). The projects the rule
// would retire next, with when. A change waits for the window's Save (state/settingsSave.ts).
// The dashboard is the owner's: an agent's key cannot change this (`retire.owner_only`).

import { Timer } from "lucide-react";
import { useId } from "react";

import { tokenStore } from "../../lib/api";
import { dayTime, plural } from "../../lib/format";
import { AUTO_DAYS, dueNext } from "../../lib/retired";
import { useStore } from "../../lib/store";
import { editRetire, retireDraftStore, useRetired } from "../../state/retired";
import { Segmented } from "../../ui/Segmented";
import { Switch } from "../../ui/Switch";

const DAYS_WORD = (days: number) => (days ? `${days} days` : "Off");

export function RetiringPane() {
  const { body, problem: unread } = useRetired();
  const { draft, busy, problem } = useStore(retireDraftStore);
  const can = Boolean(useStore(tokenStore)) && Boolean(body?.editable) && !busy;
  const kept = useId(), keptSays = useId(), daysId = useId();
  if (!body) return <p role="status" className="text-ink-2">{unread ?? "Loading"}</p>;
  const auto = body.auto;
  const days = draft.days ?? auto.days, include = draft.include_kept ?? auto.include_kept;
  const shown = dueNext({ ...auto, include_kept: include });  // as the rule being set would
  const now = Date.now() / 1000;
  return (
    <div className="grid gap-4">
      {problem && <p role="alert" className="text-sm font-medium">{problem}</p>}
      <div className="grid gap-2">
        <span id={daysId} className="text-sm font-semibold">Retire by itself after</span>
        <Segmented labelledBy={daysId} disabled={!can} value={days}
          choices={AUTO_DAYS.map((value) => ({ value, label: DAYS_WORD(value) }))} onChange={(next) => editRetire({ days: next })} />
        <p className="max-w-read text-sm text-ink-2">Counted from the project's last finished job on any node. A project you keep
          (the pin on Storage) never retires by itself. Three days before, a notice under To know lets you keep it.</p>
      </div>
      <div className="flex items-start gap-3">
        <Switch checked={include} disabled={!can || !days} labelledBy={kept} describedBy={keptSays} onChange={(next) => editRetire({ include_kept: next })} />
        <span className="grid gap-1">
          <span id={kept} className="font-medium">Include projects with kept files</span>
          <span id={keptSays} className="max-w-read text-sm text-ink-2">Kept files are what a job saved for you to fetch; they cannot be
            made again. Off: such a project waits for you to retire it by hand.</span>
        </span>
      </div>
      {days > 0 && (
        <section aria-label="Next to retire" className="grid gap-2">
          <h3 className="text-sm font-semibold">Next to retire</h3>
          {auto.days === days && shown.length ? (
            <ul className="grid gap-1">
              {shown.map((n) => (
                <li key={n.project} className="flex flex-wrap items-start gap-x-2 text-sm">
                  <Timer aria-hidden className="status-icon mt-hair size-icon-s flex-none text-ink-2" />
                  <b className="font-semibold">{n.project}</b>
                  <span className="text-ink-2">{dayTime(n.due_at, now)}{n.kept_files ? `, its kept files of ${plural(n.kept_files, "job")} go too` : ""}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-ink-2">{auto.days === days ? "No project comes near it." : "Saved, the list shows what this rule retires next."}</p>
          )}
        </section>
      )}
    </div>
  );
}
