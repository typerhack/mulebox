// Storage's Retired tab (docs/design-system/m33/retired.html, option A): the rule that retires by
// itself above the list it fills, with the next project due and "Keep it here"; then the total
// freed and a row per project retired now; then the way to every retirement, past ones too, on
// the Retired page. The rule itself is set in the Settings window, Retiring.

import { Archive, Settings, Timer } from "lucide-react";
import { useState } from "react";

import { bytes, dayTime, plural } from "../../lib/format";
import { autoText, current, dueNext, type Auto, type RetiredBody } from "../../lib/retired";
import { openSettings } from "../../state/settings";
import { keepHere } from "../../state/retired";
import { Button } from "../../ui/Button";
import { RetiredRows } from "./RetiredRows";

export function AutoLine({ auto, editable, now }: { auto: Auto; editable: boolean; now: number }) {
  const [problem, setProblem] = useState<string | null>(null);
  const next = dueNext(auto)[0];
  return (
    <section aria-label="Retire by itself" className="ret-auto">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="max-w-read min-w-0 flex-1 basis-col-l">
          <strong className="font-semibold">{autoText(auto)}</strong>{" "}
          <span className="text-ink-2">{auto.days ? "Its space is freed, its history stays. A project you keep never retires by itself."
            : "Choose the days, and a project with no job for that long retires by itself: its space is freed, its history stays."}</span>
        </p>
        <Button onClick={(event) => openSettings({ cat: "retiring" }, event.currentTarget)}>
          <Settings aria-hidden className="size-icon-s" />Change in Settings
        </Button>
      </div>
      {next && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <span className="inline-flex min-w-0 items-start gap-1 font-medium">
            <Timer aria-hidden className="status-icon mt-hair size-icon-s flex-none text-ink-2" />
            <span>Next: {next.project}, retires {dayTime(next.due_at, now)}{next.kept_files ? `; its kept files of ${plural(next.kept_files, "job")} go too` : ""}.</span>
          </span>
          {editable && (
            <button type="button" className="font-medium underline touch:min-h-ctl-touch"
              onClick={() => void keepHere(next.project).then(setProblem)}>Keep it here</button>
          )}
          {problem && <span role="alert" className="font-medium">{problem}</span>}
        </p>
      )}
    </section>
  );
}

export function RetiredTab({ body, now }: { body: RetiredBody | null; now: number }) {
  if (!body) return <p role="status" className="text-sm text-ink-2">Reading the retired projects</p>;
  const list = current(body);
  const freed = list.reduce((sum, r) => sum + r.freed, 0);
  return (
    <div className="grid min-w-0 gap-3">
      <AutoLine auto={body.auto} editable={body.editable} now={now} />
      {list.length ? (
        <>
          <p className="text-sm text-ink-2"><b className="num font-semibold text-ink-1">{plural(list.length, "retired project")}</b>,{" "}
            <span className="num">{bytes(freed)}</span> freed. They are in no other list; a new job brings one back by itself.</p>
          <RetiredRows list={list} now={now} editable={body.editable} />
        </>
      ) : (
        <p className="flex items-start gap-2 text-sm text-ink-2">
          <Archive aria-hidden className="mt-hair size-icon-s flex-none" />
          No project is retired. The archive button on a project's row in Projects retires it: it leaves the everyday lists and gives its space back.
        </p>
      )}
      <p className="text-sm"><a href="#/retired" className="font-medium underline">Every retirement, past ones too</a></p>
    </div>
  );
}
