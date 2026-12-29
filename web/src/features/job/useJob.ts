// One job's detail, told as it changes while it is unfinished (lib/watched.ts). The live log's `end` event brings the final state, after which nothing is asked.

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, getJson } from "../../lib/api";
import type { JobDetail } from "../../lib/types";
import { watched } from "../../lib/watched";

const ASK_EVERY_MS = 5000;

export interface JobState {
  job: JobDetail | null;
  first: JobDetail | null;   // as it was when the page opened
  error: string | null;
  unknown: boolean;          // the node has no such job
  finish: (final: JobDetail) => void;
  merge: (part: Partial<JobDetail>) => void;
}

export function useJob(jobId: string): JobState {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [first, setFirst] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unknown, setUnknown] = useState(false);
  const ended = useRef(false);
  // A finished job sent through the relay: asked again, as its kept files may be fetched from away (M27.21).
  const moving = useRef(false);
  const stop = useRef<() => void>(undefined);

  useEffect(() => {
    let gone = false, opened = false;
    ended.current = false;
    moving.current = false;
    setJob(null);
    setFirst(null);
    setError(null);
    setUnknown(false);
    const address = `/api/jobs/${encodeURIComponent(jobId)}`;
    const ask = () => getJson<JobDetail>(address)
      .then((fresh) => {
        if (gone || (ended.current && !moving.current)) return;
        // a job sent through the relay may be fetched from away at any time: its page keeps asking
        moving.current = Boolean((fresh.transfer && fresh.transfer.state !== "done") || fresh.via_relay);
        setJob(fresh);
        if (!opened) setFirst(fresh);
        opened = true;
        if (ended.current && !moving.current) stop.current?.();
      })
      .catch((failure: unknown) => {
        // Later failures are left to the next try, and the log shows the connection.
        if (gone || opened) return;
        setUnknown(failure instanceof ApiError && failure.status === 404);
        setError(failure instanceof Error ? failure.message : "no answer");
      });
    stop.current = watched(() => [address], ask, ASK_EVERY_MS);
    return () => { gone = true; stop.current?.(); };
  }, [jobId]);

  const finish = useCallback((final: JobDetail) => { ended.current = true; if (!moving.current) stop.current?.(); setJob(final); }, []);
  const merge = useCallback((part: Partial<JobDetail>) => setJob((had) => (had ? { ...had, ...part } : had)), []);
  return { job, first, error, unknown, finish, merge };
}
