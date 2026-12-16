// Before a project is retired (docs/design-system/m33/retired.html, option A, the confirmation):
// what it leaves, what goes on each node with its size, what stays, an optional reason, and the
// one red button that carries the figure. Read from the node's own preview, so what it holds,
// what holds it back (a job, a pause, a hold, a keep mark) and its kept files are the node's
// word. A node that is offline is cleaned when it is back; one on an older mulebox keeps its
// files, said so and never counted. Docker images stay (the owner, 2026-12-16).

import { Archive, TriangleAlert } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { problemText } from "../../lib/api";
import { bytes, plural } from "../../lib/format";
import { readPreview, type Preview } from "../../lib/retired";
import { say } from "../../state/notices";
import { retireProject } from "../../state/retired";
import { Button } from "../../ui/Button";
import { cx } from "../../ui/cx";

const SHARED: Record<string, string> = { browsers: "The browsers every project shares", toolchains: "The toolchains every project shares" };

interface Props {
  project: string;
  onDone: () => void;               // retired, and said in a toast
  onCancel: () => void;
  plain?: boolean;                  // in a window: no box of its own
}

function Goes({ preview }: { preview: Preview }) {
  const { nodes, kept_files: kept, snapshot_bytes: snapshot } = preview;
  return (
    <div className="grid min-w-0 content-start gap-1">
      <h4 className="text-sm font-semibold">Goes, <span className="num">{bytes(preview.total_bytes)}</span></h4>
      <ul className="ret-list">
        {nodes.map((n) => (
          <li key={n.node}>
            <span className="min-w-0">
              On {n.node}: {n.folders ? plural(n.folders, "branch folder") : "its folder"}{n.caches ? " and its package caches" : ""}
              {!n.supported ? <span className="text-ink-2">, not removed: it runs an older mulebox</span>
                : !n.online ? <span className="text-ink-2">, removed when it is back online</span> : null}
            </span>
            <span className="num">{n.supported && n.bytes !== null ? bytes(n.bytes) : "-"}</span>
          </li>
        ))}
        {snapshot > 0 && <li><span>Its last snapshot, on the coordinator</span><span className="num">{bytes(snapshot)}</span></li>}
        {kept.jobs > 0 && (
          <li className="font-medium">
            <span className="inline-flex min-w-0 items-start gap-1">
              <TriangleAlert aria-hidden className="status-icon mt-hair size-icon-s flex-none text-warning" />
              Kept files of {plural(kept.jobs, "job")}: they cannot be made again
            </span>
            <span className="num">{bytes(kept.bytes)}</span>
          </li>
        )}
        {(preview.twins ?? []).map((twin) => (
          <li key={twin}><span className="min-w-0">The folders of {twin} too: its name differs only in case, so on a Mac's disk they are the same</span><span /></li>
        ))}
        {!nodes.length && !snapshot && !kept.jobs && <li><span className="text-ink-2">Nothing on disk now</span><span /></li>}
      </ul>
    </div>
  );
}

function Stays({ preview }: { preview: Preview }) {
  return (
    <div className="grid min-w-0 content-start gap-1">
      <h4 className="text-sm font-semibold">Stays</h4>
      <ul className="ret-list">
        <li><span>Its job history and logs</span><span className="num">{plural(preview.jobs, "job")}</span></li>
        {preview.stays.images && <li><span>Its Docker images</span><span /></li>}
        {preview.stays.shared.map((name) => <li key={name}><span>{SHARED[name] ?? `The shared ${name}`}</span><span /></li>)}
        <li><span>Its settings: its order level, smart CI, keep marks</span><span /></li>
      </ul>
    </div>
  );
}

export function RetireConfirm({ project, onDone, onCancel, plain }: Props) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const why = useId();
  useEffect(() => {
    let live = true;
    readPreview(project).then((found) => { if (live) setPreview(found); },
      (failure) => { if (live) setUnread(`What would go could not be read. ${problemText(failure)}`); });
    return () => { live = false; };
  }, [project]);

  const retire = async () => {
    if (busy) return;
    setBusy(true);
    setProblem(null);
    const failed = await retireProject(project, reason);
    setBusy(false);
    if (failed) setProblem(failed);
    else {
      say({ head: `Retired ${project}.`, rest: "Each node frees its space at its next check-in. A new job brings it back.",
            link: { href: "#/storage/retired", text: "See the retired projects" } }, { keep: true });
      onDone();
    }
  };
  const blocked = preview ? preview.blockers : [];
  return (
    <div role="group" aria-label={`Retire ${project}`}
      className={cx("grid min-w-0 gap-3 wrap-anywhere", !plain && "my-2 rounded-m border border-line-strong bg-surface-2 p-3")}>
      <p className="max-w-read"><strong className="font-semibold">Retire {project}:</strong> it leaves Usage, Storage's lists,
        Statistics, the Order window and the pickers, on every node. A new job brings it back by itself and starts cold.
        The files cannot be brought back.</p>
      {!preview ? <p role="status" className="text-sm text-ink-2">{unread ?? "Reading what it holds"}</p> : (
        <div className="ret-goes"><Goes preview={preview} /><Stays preview={preview} /></div>
      )}
      {blocked.length > 0 && (
        <div role="alert" className="grid gap-1 text-sm">
          <p className="font-semibold">It cannot be retired now:</p>
          <ul className="grid list-disc gap-1 pl-5">{blocked.map((text) => <li key={text}>{text}</li>)}</ul>
        </div>
      )}
      {preview && !blocked.length && (
        <label htmlFor={why} className="grid max-w-col-l gap-1 text-sm text-ink-2">Why, shown on the Retired page (optional)
          <input id={why} type="text" value={reason} maxLength={200} placeholder="finished, replaced by another project"
            onChange={(event) => setReason(event.target.value)}
            className="h-ctl w-full min-w-0 rounded-m border border-line-strong bg-surface-1 px-2 text-sm text-ink-1 placeholder:text-ink-3 touch:h-ctl-touch" />
        </label>
      )}
      {problem && <p role="alert" className="text-sm font-semibold">{problem}</p>}
      <div className="flex flex-wrap items-center justify-end gap-2">
        <Button tone="ghost" disabled={busy} onClick={onCancel}>Keep it here</Button>
        {preview && !blocked.length && (
          <Button tone="danger" disabled={busy} onClick={() => void retire()}
            className="h-auto! min-h-ctl max-w-full py-1 text-left whitespace-normal! touch:min-h-ctl-touch">
            <Archive aria-hidden className="size-icon-s" />{busy ? "Retiring" : `Retire and free ${bytes(preview.total_bytes)}`}
          </Button>
        )}
      </div>
    </div>
  );
}
