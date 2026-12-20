// One job's detail, asked for again every 5 s while it is unfinished, and when the tab comes
// back. The live log's `end` event brings the final state, after which nothing is asked.

import { useCallback, useEffect, useRef, useState } from "react";

import { getJson } from "../../lib/api";
import type { JobDetail } from "../../lib/types";

const ASK_EVERY_MS = 5000;

export interface JobState {
  job: JobDetail | null;
  first: JobDetail | null;   // as it was when the page opened
  error: string | null;
  finish: (final: JobDetail) => void;
  merge: (part: Partial<JobDetail>) => void;
}

export function useJob(jobId: string): JobState {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [first, setFirst] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const ended = useRef(false);
  // A finished job sent through the relay: asked again, as its kept files may be fetched from away (M27.21).
  const moving = useRef(false);

  useEffect(() => {
    let gone = false;
    ended.current = false;
    setJob(null);
    setFirst(null);
    setError(null);
    const ask = (opening: boolean) => getJson<JobDetail>(`/api/jobs/${encodeURIComponent(jobId)}`)
      .then((fresh) => {
        if (gone || (ended.current && !moving.current)) return;
        // a job sent through the relay may be fetched from away at any time: its page keeps asking
        moving.current = Boolean((fresh.transfer && fresh.transfer.state !== "done") || fresh.via_relay);
        setJob(fresh);
        if (opening) setFirst(fresh);
      })
      .catch((failure: unknown) => {
        // Later failures are left to the next try, and the log shows the connection.
        if (!gone && opening) setError(failure instanceof Error ? failure.message : "no answer");
      });
    void ask(true);
    const asking = () => !document.hidden && (!ended.current || moving.current);
    const timer = setInterval(() => { if (asking()) void ask(false); }, ASK_EVERY_MS);
    const onShow = () => { if (asking()) void ask(false); };
    document.addEventListener("visibilitychange", onShow);
    return () => { gone = true; clearInterval(timer); document.removeEventListener("visibilitychange", onShow); };
  }, [jobId]);

  const finish = useCallback((final: JobDetail) => { ended.current = true; setJob(final); }, []);
  const merge = useCallback((part: Partial<JobDetail>) => setJob((had) => (had ? { ...had, ...part } : had)), []);
  return { job, first, error, finish, merge };
}
