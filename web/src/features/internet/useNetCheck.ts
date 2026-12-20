// Check now for the internet: each node asked checks at once, and only the internet
// (`check-internet`, an ask of its own: the health checks' Check now can withhold what a node
// offers or start a cleanup). An answer is a round that started after the ask: the node's
// `answers` counts those, and its `boot` tells a worker started again since, whose count began
// anew, so neither a round already under way nor a restart is taken for the answer, nor a
// restart for a timeout. Waits a minute at most, then says so.

import { useEffect, useState } from "react";

import { controlMachine, problemText } from "../../lib/api";
import { internetOf } from "../../lib/internet";
import type { Machine } from "../../lib/types";

const ANSWER_WAIT_MS = 60_000;

interface Mark { answers: number; boot: number | null }
const markOf = (m: Machine): Mark => ({ answers: internetOf(m)?.answers ?? 0, boot: internetOf(m)?.boot ?? null });
// Answered: one more answer in the same run, or any answer from a run started since the ask.
export const answeredSince = (asked: Mark, now: Mark) =>
  now.boot !== asked.boot ? now.answers > 0 : now.answers > asked.answers;

export function useNetCheck(nodes: Machine[]) {
  const marks = Object.fromEntries(nodes.map((m) => [m.name, markOf(m)]));
  const [asked, setAsked] = useState<Record<string, Mark> | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const answered = asked !== null && Object.entries(asked).every(([name, mark]) => !marks[name] || answeredSince(mark, marks[name]));
  const waiting = asked !== null && !answered;
  useEffect(() => { if (answered) setAsked(null); }, [answered]);
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => { setAsked(null); setProblem("No answer yet; the node checks again on its own every 30 s."); }, ANSWER_WAIT_MS);
    return () => clearTimeout(timer);
  }, [waiting]);
  const ask = async () => {
    setProblem(null);
    setAsked(marks);
    try {
      await Promise.all(nodes.map((m) => controlMachine(m.name, "check-internet")));
    } catch (failure) {
      setAsked(null);
      setProblem(`Not asked. ${problemText(failure)}`);
    }
  };
  return { ask, waiting, problem };
}
