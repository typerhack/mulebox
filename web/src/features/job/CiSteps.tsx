// The Steps panel of a GitHub job: how far the job is while it runs (CiProgress.tsx), every step
// as it starts with what it took and what it usually takes, and a step's output once the runner
// writes it, often only when the step ends (lib/cilog.ts). GitHub has it second by second, and
// the result.

import { Clock } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { parseCiLog, stepKeys, stepSeconds, type CiStep } from "../../lib/cilog";
import { duration } from "../../lib/format";
import type { JobDetail, Progress } from "../../lib/types";
import { LinkButton } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Status } from "../../ui/Status";
import { CiProgress } from "./CiProgress";
import { LOG_BOX, StreamState } from "./LogPanel";
import { useLog } from "./useLog";

const KEEP_CHARS = 1024 * 1024;

interface Props {
  job: JobDetail;
  now: number;
  progress?: Progress | null;  // the live figure, from the queue's row for this job
  onState: (state: string) => void;
  onEnd: (job: JobDetail, atEnd: boolean) => void;
}

const WORDS: Record<string, string> = { passed: "Passed", failed: "Failed", cancelled: "Cancelled",
                                        skipped: "Skipped", running: "Running" };

export function CiSteps({ job, now, progress, onState, onEnd }: Props) {
  const [text, setText] = useState("");
  const onChunk = useCallback((chunk: string) => setText((had) => (had + chunk).slice(-KEEP_CHARS)), []);
  const { stream, note } = useLog(job.job_id, { onChunk, onState, onEnd: (final) => onEnd(final, true) });
  const { steps, other } = useMemo(() => parseCiLog(text), [text]);
  const keys = useMemo(() => stepKeys(steps), [steps]);
  const usual = job.ci_usual?.stages ?? {};
  const running = job.state !== "finished";
  const failedStep = job.ci_result?.step;
  // The step's own result once the log has it; before that (or in a log from before step
  // results), the job's failed step, the last step while the job runs, else passed.
  const stateOf = (step: CiStep, index: number): string => step.result
    ?? (step.name === failedStep ? "failed"
      : running && index === steps.length - 1 ? "running" : "passed");

  return (
    <Panel title="Steps" label="Steps and output" strong
      note={(
        <span className="inline-flex flex-wrap items-center justify-end gap-2 font-normal">
          <StreamState stream={stream} />
          <LinkButton tone="ghost" href={`/api/jobs/${encodeURIComponent(job.job_id)}/log.txt`}>Full log as text</LinkButton>
        </span>
      )}>
      {running && <CiProgress progress={progress} />}
      <ol className="divide-y divide-line">
        {steps.map((step, index) => {
          const state = stateOf(step, index);
          const took = state === "skipped" ? null : stepSeconds(step, now);
          const word = step.result || state !== "passed" ? WORDS[state] : running ? "Started" : "Done";
          const usually = typeof usual[keys[index]] === "number" ? `, usually ${duration(usual[keys[index]])}` : "";
          const head = (
            <>
              <Status state={state} word={word} iconOnly />
              <span className="min-w-0 flex-1 break-words">{step.name}</span>
              {step.output && <span className="text-sm text-ink-3">output</span>}
              <span className="num whitespace-nowrap text-right text-sm text-ink-2"
                    title={took === null ? undefined : `${word}: ${duration(took)}${step.endedAt === null && state === "running" ? " so far" : ""}${usually}`}>
                {took === null ? "" : duration(took)}
              </span>
            </>
          );
          return (
            <li key={`${step.name}-${index}`}>
              {step.output ? (
                <details open={state !== "passed"}>
                  <summary className="flex min-h-tab touch:min-h-ctl-touch cursor-pointer items-center gap-2">{head}</summary>
                  <pre className={`${LOG_BOX} mb-2`}>{step.output}</pre>
                </details>
              ) : <div className="flex min-h-tab touch:min-h-ctl-touch items-center gap-2">{head}</div>}
            </li>
          );
        })}
      </ol>
      {other && <pre tabIndex={0} aria-label="Other output" className={`${LOG_BOX} mt-2`}>{other}</pre>}
      <p role="status" className="mt-2 flex items-start gap-2 text-sm text-ink-2">
        <Clock aria-hidden className="mt-px size-icon-s" />
        <span>{note || "The runner hands over a step's output in blocks, or when the step ends. GitHub has every line."}</span>
      </p>
    </Panel>
  );
}
