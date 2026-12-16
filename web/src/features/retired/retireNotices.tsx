// Retiring by itself, said ahead (M33.4): a project the rule retires within three days is a notice
// under "To know", with when and Keep it, which restarts its clock. It may be hidden for a day;
// it is gone once the project runs a job, is kept, or retired.

import { Timer } from "lucide-react";
import { useState } from "react";

import { dayTime, plural } from "../../lib/format";
import { dueNext, type Auto, type AutoNext } from "../../lib/retired";
import { keepHere } from "../../state/retired";
import { Button } from "../../ui/Button";
import { NoticeBody, type Notice } from "../notices/NoticeRow";

function KeepIt({ project }: { project: string }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <>
      <Button disabled={busy} onClick={() => { setBusy(true); void keepHere(project).then((failed) => { setBusy(false); setProblem(failed); }); }}>
        {busy ? "Keeping" : "Keep it"}
      </Button>
      {problem && <span role="alert" className="text-sm font-medium">{problem}</span>}
    </>
  );
}

const words = (next: AutoNext, days: number) =>
  `It has run no job for ${plural(days, "day")} by then. Its space is freed and it leaves the everyday views; its history stays, and a new job brings it back.${
    next.kept_files ? ` Its kept files of ${plural(next.kept_files, "job")} go too.` : ""}`;

export function retireNotices(auto: Auto | null | undefined, editable: boolean, now = Date.now() / 1000): Notice[] {
  if (!auto?.days) return [];
  return dueNext(auto).filter((next) => next.warned).map((next): Notice => ({
    id: `retire:${next.project}`, group: "know", level: "calm", hideable: true, Icon: Timer,
    content: (
      <NoticeBody head={`${next.project} retires by itself ${dayTime(next.due_at, now)}.`} rest={words(next, auto.days)}>
        {editable && <KeepIt project={next.project} />}
      </NoticeBody>
    ),
  }));
}
