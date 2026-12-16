import { cleanup, render, screen, within } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { parseCiLog } from "../../lib/cilog";
import { provenSkip, skipWhy, stepList } from "../../lib/skipWhy";
import type { Job, JobDetail, SmartAnswer } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { KindCell } from "../history/KindCell";
import { SavedLine } from "../history/HistoryTable";
import { SkipLine } from "../jobs/SkipLine";
import { CiSteps } from "./CiSteps";

// The log as the worker writes it, fed to the Steps panel as if it streamed.
let LOG = "";
vi.mock("./useLog", () => ({
  useLog: (_id: string, handlers: { onChunk: (text: string) => void }) => {
    useEffect(() => { handlers.onChunk(LOG); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
    return { stream: "ended", note: "" };
  },
}));
afterEach(cleanup);

const T0 = Date.parse("2026-12-16T14:52:00Z") / 1000;
const at = (s: number) => new Date((T0 + s) * 1000).toISOString().replace(/\.\d+Z$/, "Z");
const step = (name: string, from: number, to: number, result = "passed") =>
  [`mulebox: step at ${at(from)}: ${name}`, `mulebox: step ${result} at ${at(to)}: ${name}`];
const LOG_IN_JOB = [
  ...step("Set up job", 0, 2), ...step("Checkout", 2, 6), ...step("Ask the node", 6, 7),
  "--- output of Ask the node", "$ mulebox passed check", "passed=true",
  ...step("Install", 7, 7, "skipped"), ...step("Test", 7, 7, "skipped"), ...step("Lint", 7, 7, "skipped"),
  ...step("Upload coverage", 7, 7, "skipped"), ...step("Complete job", 7, 8)].join("\n");

// A step as the node names it: its name and the second it started.
const ref = (name: string, s: number) => ({ name, started_at: T0 + s });

// Answers as the node sends them, with what it proved (coordinator/skip_proof.py).
const YES: SmartAnswer = { passed: true, why: "these files passed the full job", job: "check", job_id: "job-01EXAMPLE7F3K2A",
                           asked_at: T0 + 6.5, usual_s: 372, passed_at: T0 - 300, took_s: 372,
                           asked_in: ref("Ask the node", 6), skipped: [ref("Install", 7), ref("Test", 7), ref("Lint", 7)] };
const UNPROVEN: SmartAnswer = { ...YES, skipped: [] };
const NO: SmartAnswer = { passed: false, why: "no full pass of exactly these files in the last 24 hours", job: "check",
                          job_id: null, asked_at: T0 + 6.5, usual_s: null, asked_in: ref("Ask the node", 6), skipped: [] };
const run = (smart?: SmartAnswer[]): JobDetail => ({
  job_id: "job-01EXAMPLEK2M9QD", project: "example-org__example-app", job: "test", state: "finished", kind: "runner",
  outcome: "passed", shown_state: "passed", smart, ci_usual: { runs: 5, stages: { "Install\n1": 41, "Test\n1": 302 } },
} as unknown as JobDetail);
const show = (smart?: SmartAnswer[], text = LOG_IN_JOB) => {
  LOG = text;
  return render(<TipProvider><CiSteps job={run(smart)} now={T0 + 60} onState={() => {}} onEnd={() => {}} /></TipProvider>);
};
const rowOf = (name: string) => screen.getByText(name, { selector: "span" }).closest("li") as HTMLElement;
const answers = () => screen.queryAllByLabelText("The node's answer");

describe("laying the node's answers on the steps", () => {
  const { steps } = parseCiLog(LOG_IN_JOB);

  it("puts each answer on its step, an unknown one above, and only a yes's skips count", () => {
    const loose = { ...NO, asked_in: null };
    const why = skipWhy([YES, loose, { ...NO, skipped: [ref("Upload coverage", 7)] }], steps);
    expect(why.at.get(2)).toHaveLength(2);
    expect(why.loose).toEqual([loose]);
    expect([...why.byAnswer]).toEqual([3, 4, 5]);
  });

  it("finds a step by its name and start, wherever the log was cut, never by its place among namesakes", () => {
    // The log kept only its end: the first Test fell out, so the second is now the first of its name.
    const twice = [...step("Test", 0, 4), ...step("Ask the node", 4, 5), ...step("Test", 5, 5, "skipped")].join("\n");
    const cut = parseCiLog(twice.slice(twice.indexOf("mulebox: step at", 10))).steps;
    const onFirst = { ...YES, asked_in: ref("Ask the node", 4), skipped: [ref("Test", 0)] };
    expect(skipWhy([onFirst], cut).byAnswer.size).toBe(0);  // the first Test is gone: nothing tagged
    const onSecond = { ...YES, asked_in: ref("Ask the node", 4), skipped: [ref("Test", 5)] };
    expect([...skipWhy([onSecond], cut).byAnswer]).toEqual([1]);  // Ask the node, then this Test
  });

  it("names no step that is in the log twice in one second, nor one with no time", () => {
    const same = [...step("Ask", 0, 0), ...step("Ask", 0, 1), "mulebox: step: Test"].join("\n");
    const parsed = parseCiLog(same).steps;
    const why = skipWhy([{ ...YES, asked_in: ref("Ask", 0) }], parsed);
    expect(why.loose).toHaveLength(1);
  });

  it("finds a proven skip, and none in a yes the node could not show, a no or an older node's answer", () => {
    expect(provenSkip([NO, YES])).toBe(YES);
    expect(provenSkip([UNPROVEN, NO])).toBeNull();
    const older: SmartAnswer = { ...YES, asked_in: undefined, skipped: undefined };
    expect(provenSkip([older])).toBeNull();
  });

  it("names a few steps, then counts", () => {
    expect(stepList(["Test"])).toBe("Test");
    expect(stepList(["Install", "Test", "Lint"])).toBe("Install, Test and Lint");
    expect(stepList(["A", "B", "C", "D", "E"])).toBe("A, B and 3 more steps");
  });
});

describe("the Steps panel with the node's answer", () => {
  it("says a yes under the step that asked, and three words on each step it skipped", () => {
    show([YES]);
    const answer = within(rowOf("Ask the node")).getByLabelText("The node's answer");
    expect(answer.textContent).toContain("Has check already passed on this node for exactly these files?");
    expect(answer.textContent).toMatch(/Yes\. The full gate passed them in job 7F3K2A at [^.]+\. It took 6m 12s\./);
    expect(answer.textContent).toContain("Install, Test and Lint were skipped. About 6m saved.");
    expect(within(answer).getByRole("link", { name: "job 7F3K2A" }).getAttribute("href")).toContain("job-01EXAMPLE7F3K2A");
    expect(rowOf("Test").textContent).toContain("Skipped: passed on the node, usually 5m 02s");
    expect(within(rowOf("Test")).queryByRole("link")).toBeNull();
  });

  it("reads the reason once: the icon of a step that says it is hidden", () => {
    show([YES]);
    expect(within(rowOf("Test")).queryByRole("img")).toBeNull();
    expect(within(rowOf("Upload coverage")).getByRole("img", { name: "Skipped" })).toBeTruthy();
  });

  it("leaves a step skipped for another reason as today", () => {
    show([YES]);
    expect(rowOf("Upload coverage").textContent).not.toContain("passed on the node");
  });

  it("says a yes the node could not show skipped anything with no So and no tags", () => {
    show([UNPROVEN]);
    expect(answers()[0].textContent).not.toContain("So");
    expect(screen.queryByText(/Skipped: passed on the node/)).toBeNull();
  });

  it("says a no in the same place, with no So", () => {
    show([NO]);
    const answer = within(rowOf("Ask the node")).getByLabelText("The node's answer");
    expect(answer.textContent).toContain("No. No full pass of exactly these files in the last 24 hours.");
    expect(answer.textContent).not.toContain("So");
    expect(rowOf("Test").textContent).not.toContain("passed on the node");
  });

  it("shows every answer of the row, each on its step, a step not known above the list", () => {
    show([{ ...NO, asked_at: T0 + 3, asked_in: null }, YES]);
    expect(answers()).toHaveLength(2);
    expect(answers()[0].closest("li")).toBeNull();  // above the list
    expect(within(rowOf("Ask the node")).getByLabelText("The node's answer").textContent).toContain("Yes.");
  });

  it("never tags a step the log shows ran, whatever an answer names", () => {
    show([{ ...YES, skipped: [ref("Checkout", 2)] }]);
    expect(rowOf("Checkout").textContent).not.toContain("passed on the node");
  });

  it("shows an answer whose step is not known even when the log has no steps yet", () => {
    show([{ ...NO, asked_in: null }], "");
    expect(answers()).toHaveLength(1);
  });

  it("says nothing more for a run with no answer kept", () => {
    show();
    expect(answers()).toHaveLength(0);
    expect(screen.queryByText(/passed on the node/)).toBeNull();
  });
});

describe("the card and History", () => {
  const finished = (smart?: SmartAnswer[]) => ({ ...run(smart), finished_at: T0 + 9, duration_s: 9 }) as Job;

  it("the card claims a skip only where proven, says an unproven yes as the node's word, nothing for a no", () => {
    render(<SkipLine job={finished([YES])} />);
    expect(screen.getByText(/Tests skipped/).textContent).toBe("Tests skipped: passed on the node in job 7F3K2A");
    cleanup();
    render(<SkipLine job={finished([UNPROVEN])} />);
    expect(screen.getByText(/The node said/).textContent).toBe("The node said these files passed in job 7F3K2A");
    cleanup();
    expect(render(<SkipLine job={finished([NO])} />).container.textContent).toBe("");
  });

  it("History says what a skip saved only where proven", () => {
    render(<SavedLine job={finished([YES])} />);
    expect(screen.getByText("saved about 6m")).toBeTruthy();
    for (const smart of [[NO], [UNPROVEN], [{ ...YES, usual_s: null }]]) {
      cleanup();
      expect(render(<SavedLine job={finished(smart)} />).container.textContent).toBe("");
    }
  });

  it("History's Kind cell says Skipped only where proven", () => {
    render(<TipProvider><KindCell job={finished([UNPROVEN])} /></TipProvider>);
    expect(screen.getByText(/The node said yes/).textContent).toBe("The node said yes: passed in job 7F3K2A");
  });
});
