// The Files panel of a job's page, beside Stages and Tests (design-system/files/, option B, the
// user's pick): a row for each `keep:` entry with what it gave or why nothing, the files left
// out past the cap by name, how long the pack stays, one download of all of it and the
// command that fetches it on the dev machine. A job that named nothing to keep has no panel.

import { Archive, CalendarClock, CircleDashed, Download, FileX, Info, Link2, Paperclip, type LucideIcon } from "lucide-react";

import { away } from "../../lib/away";
import { filesView, untilText, type FilesView, type LeftKind, type LeftOut } from "../../lib/files";
import { bytes, day, plural } from "../../lib/format";
import type { JobDetail } from "../../lib/types";
import { LinkButton } from "../../ui/Button";
import { CopyButton } from "../../ui/Copy";
import { cx } from "../../ui/cx";
import { Panel } from "../../ui/Panel";

const LEFT_ICON: Record<LeftKind, LucideIcon> = { cap: FileX, none: CircleDashed, link: Link2, other: CircleDashed };

// One thing left out: of the entry itself ("Kept nothing: it matches nothing.") or of a file.
function Left({ left, entry }: { left: LeftOut; entry?: string }) {
  const Icon = LEFT_ICON[left.kind];
  const own = entry !== undefined && left.path.replace(/\/+$/, "") === entry.replace(/\/+$/, "");
  return (
    <span className="flex basis-full items-start gap-2 text-sm text-ink-2">
      <Icon aria-hidden className={cx("status-icon mt-hair size-icon-s flex-none", left.kind === "cap" && "text-warning")} />
      <span className="min-w-0 wrap-anywhere">
        {own ? `Kept nothing: it ${left.why}.`
             : <>Left out, {left.why}: <code className="text-xs text-ink-1">{left.path}</code>{left.kind === "cap" && ". Files go in smallest first."}</>}
      </span>
    </span>
  );
}

const Line = ({ Icon, children }: { Icon: LucideIcon; children: React.ReactNode }) => (
  <p className="flex items-start gap-2 text-sm text-ink-2">
    <Icon aria-hidden className="mt-hair size-icon-s flex-none" /><span className="min-w-0">{children}</span>
  </p>
);

const stay = (view: FilesView) => (view.days ? ` Files stay ${plural(view.days, "day")} after a job (files_days).` : "");

function Foot({ view, job, now }: { view: FilesView; job: JobDetail; now: number }) {
  const kept = `${plural(view.count, "file")} (${view.size})`;
  if (view.pack === "wait") return <Line Icon={Info}>Kept when the job ends, whatever its result, once its command has started.</Line>;
  if (view.pack === "none") {
    return (
      <Line Icon={Info}>
        Nothing to download.{job.files ? " The job's log names each entry as it looked for it." : " The job did not reach its command, so it kept nothing."}
      </Line>
    );
  }
  if (view.pack === "gone") {
    return <Line Icon={CalendarClock}>Its {kept} were removed{view.until ? ` on ${day(view.until, now)}` : ""}.{stay(view)}</Line>;
  }
  if (view.pack === "retired") {
    return <Line Icon={Archive}>Its {kept} were removed when the project was retired{view.retiredAt ? `, ${day(view.retiredAt, now)}` : ""}. Bringing the project back does not bring them back.</Line>;
  }
  if (view.pack === "lost") return <Line Icon={Info}>Its {kept} are not on this node: the pack did not arrive from the job's node.</Line>;
  const until = view.until ? untilText(view.until, now) : null;
  const size = job.files_pack?.bytes;
  return (
    <>
      {until && <Line Icon={CalendarClock}>Here until <b className="font-semibold text-ink-1">{until.on}</b>, {until.left}.{stay(view)}</Line>}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {!away() && <LinkButton href={view.href} download title={typeof size === "number" ? `One file of ${bytes(size)}` : undefined}>
          <Download aria-hidden className="size-icon-s" />Download all (.tar.gz)
        </LinkButton>}
        <span className="inline-flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-2">
          {away() ? "On this machine" : "or on the dev machine"} <code className="min-w-0 text-xs wrap-anywhere text-ink-1">{view.command}</code>
          <CopyButton text={view.command} label="Copy the command" />
        </span>
      </div>
    </>
  );
}

// Of an entry with files left out, how many it still gave is not reported: its lines say what is known.
const GAVE = { nothing: "nothing", kept: "kept", some: "", unknown: "" } as const;

export function FilesPanel({ job, now }: { job: JobDetail; now: number }) {
  const view = filesView(job, now);
  if (!view) return null;
  const alone = view.entries.length === 1 && view.entries[0].gave === "kept";  // then the total is its own
  return (
    <Panel title="Files" label="Files" icon={<Paperclip aria-hidden className="size-icon-s" />} note={view.note}>
      <dl className="grid min-w-0">
        {view.entries.map((row) => (
          <div key={row.entry} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-t border-line py-2 first:border-t-0 first:pt-0">
            <dt className="min-w-0 font-mono font-medium wrap-anywhere">{row.entry}</dt>
            <dd className={cx("num", row.gave !== "kept" && "text-ink-2")}>
              {alone ? <><b className="font-semibold">{view.count}</b> {view.count === 1 ? "file" : "files"} <span className="text-ink-2">{view.size}</span></> : GAVE[row.gave]}
            </dd>
            {row.left.map((left) => <dd key={left.path} className="basis-full"><Left left={left} entry={row.entry} /></dd>)}
          </div>
        ))}
      </dl>
      {(view.others.length > 0 || view.unnamed > 0) && (
        <div className="grid gap-1 border-t border-line py-2">
          <p className="text-sm font-semibold text-ink-2">Also left out</p>
          {view.others.map((left) => <Left key={left.path} left={left} />)}
          {view.unnamed > 0 && <p className="text-sm text-ink-2">and {view.unnamed} more, named in the job's log.</p>}
        </div>
      )}
      <div className="grid gap-2 border-t border-line pt-2"><Foot view={view} job={job} now={now} /></div>
    </Panel>
  );
}
