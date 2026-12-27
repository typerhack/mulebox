// What the actions menus offer: three dots on every job card and waiting row, and "Queue
// actions" for everything at once. Each item sends the same request as its command
// (`mulebox pause|resume|first|up|down|last|boost|normal|cancel`, `mulebox machine pause|resume`),
// and only the items that apply to the job as it is now are listed.

import { ChevronDown, ChevronUp, ChevronsDown, ChevronsUp, Cloud, Copy, ExternalLink, Feather, Minus, Pause, Play, ScrollText,
         Server, Snowflake, Undo2, X, Zap, type LucideIcon } from "lucide-react";

import { cancelJob, controlJob, controlMachine, releaseHold, type JobAction } from "./api";
import { choiceText } from "./estimate";
import { holdNode, holder } from "./hold";
import { RUNNING, WAITING, jobHref, plural, safeUrl } from "./format";
import { go } from "./router";
import type { Job, Machine, MachinesPanel, QueueSnapshot } from "./types";
import { keyOf, lightNameOf } from "./light";
import { sayBoost } from "../state/boost";
import { say } from "../state/notices";
import { openSettings } from "../state/settings";
import { copyText } from "../ui/Copy";
import type { MenuGroups, MenuItem } from "../ui/Menu";

const item = (id: string, Icon: LucideIcon, label: string, hint: string, run: MenuItem["run"],
              danger: { sure?: string } | null = null): MenuItem =>
  ({ id, Icon, label, hint, run, danger: Boolean(danger), sure: danger?.sure });
const doing = (word: string, one: MenuItem): MenuItem => ({ ...one, doing: word });
const control = (job: Job, action: JobAction) => () => controlJob(job.job_id, action);
// A boost that took another job's says so (state/boost.ts): the queue redrawn alone does not.
const boostIt = (job: Job) => async () => sayBoost(job, await controlJob(job.job_id, "boost"));
// One running job per machine is boosted (coordinator/job_control.py): boosting takes it over.
const BOOST_RUNNING = "Gets the CPU and disk first and takes over any boost there; nothing new starts beside it";

// How GitHub runs on its own runners or the node's, for the choice that has no action here.
const RUNNERS_GUIDE = "https://typerhack.github.io/mulebox/github-runners.html";

// What would start a waiting job sooner, as the node says (M16.13): a boost with the start it
// would give, another node that is free now (its flag to copy, as the page cannot move a job to
// another node), GitHub's own runners (a change in the workflow, so the guide). They lead the menu.
function sooner(job: Job, now: number): { boost: string | null; items: MenuItem[] } {
  let boost: string | null = null;
  const items: MenuItem[] = [];
  for (const choice of WAITING.has(job.state) ? job.estimate?.choices ?? [] : []) {
    const words = choiceText(choice, now);
    if (!words) continue;
    if (choice.kind === "boost") boost = `${words.gives[0].toUpperCase()}${words.gives.slice(1)}, ahead of every waiting job not boosted`;
    else if (choice.kind === "elsewhere") {
      items.push(item(`on-${choice.node}`, Server, words.name, `Copy --on ${choice.node}: sent again with it, it starts now`,
                      () => copyText(`--on ${choice.node}`)));
    } else {
      items.push(item("github-runners", Cloud, words.name, "No wait in this line: runs-on in the workflow, the project's choice",
                      () => { window.open(RUNNERS_GUIDE, "_blank", "noopener"); }));
    }
  }
  return { boost, items };
}

function moves(job: Job, total: number): MenuItem[] {
  const at = job.position ?? 0;
  return [
    at > 1 && item("first", ChevronsUp, "Move to the front", "Starts before every other waiting job", control(job, "first")),
    at > 1 && item("up", ChevronUp, "Move up one", `To #${at - 1} in line`, control(job, "up")),
    at < total && item("down", ChevronDown, "Move down one", `To #${at + 1} in line`, control(job, "down")),
    at < total && item("last", ChevronsDown, "Move to the end", "Every other waiting job goes first", control(job, "last")),
  ].filter(Boolean) as MenuItem[];
}
const inLine = (job: Job, total: number) => (WAITING.has(job.state) && job.position ? moves(job, total) : []);

// A light job's shortcut to the Settings window's Light jobs, opened at it (M16.18).
function lightItem(job: Job): MenuItem | null {
  const name = job.light ? lightNameOf(job) : null;
  return name && item("light", Feather, "Light job settings", "What its runs used, and a switch to always take a slot",
                      () => openSettings({ cat: "light", part: keyOf(name) }));
}

// A GitHub run's slot: it moves, or is boosted (it goes first), while it waits; once it runs, its
// runner is frozen or boosted
// (runners/runner_controls.py). Cancel asks GitHub, which owns the run (runners/cancel_run.py).
function runnerGroups(job: Job, total: number, open: MenuItem, now: number): MenuGroups {
  const running = RUNNING.has(job.state);
  const run = safeUrl(job.run_url);
  const hold = !running ? null : job.paused
    ? item("resume", Play, "Resume", "The runner goes on where it stopped", control(job, "resume"))
    : item("freeze", Snowflake, "Freeze", "Stops the runner and its containers; a long freeze can fail the run",
           control(job, "pause"));
  const soon = sooner(job, now);
  const boost = job.boost
    ? item("calm", Minus, "End boost", "Shares the machine again", control(job, "normal"))
    : item("boost", Zap, "Boost", running ? BOOST_RUNNING : soon.boost ?? "Goes first, then gets its machine to itself",
           boostIt(job));
  const github = run && item("github", ExternalLink, "Open on GitHub", "The run, its steps and its output there",
                             () => { window.open(run, "_blank", "noopener"); });
  const cancel = run && item("cancel", X, "Cancel on GitHub", "Asks GitHub to cancel the run; the slot frees",
                             () => cancelJob(job.job_id), { sure: "Yes, cancel the run" });
  const first = soon.boost ? [[boost, ...soon.items]] : soon.items.length ? [soon.items] : [];
  return [...first, [hold], inLine(job, total), soon.boost ? [lightItem(job), open, github] : [boost, lightItem(job), open, github], [cancel]]
    .map((group) => group.filter(Boolean) as MenuItem[]);
}

// A person's hold on a node: Release comes first and asks once more, with "Keep hold" where the
// pointer already is (`mulebox release`); while it waits it moves in line like a job.
function holdGroups(job: Job, total: number): MenuGroups {
  const held = RUNNING.has(job.state), node = holdNode(job), who = holder(job);
  const release: MenuItem = {
    ...item("release", Undo2, "Release", held ? `Give ${node} back now; waiting jobs start`
                                              : "Take the hold out of the line before it starts",
            () => releaseHold(job.job_id), {}),
    ask: { keep: "Keep hold", go: "Release now",
           words: held ? `Give ${node} back now? Whatever ${who} runs there loses the node, and waiting jobs start.`
                       : `Take the hold for ${who} out of the line?` },
  };
  return [[release], inLine(job, total),
          [item("copy", Copy, "Copy its id", `${job.job_id}, for mulebox release or status`,
                () => copyText(job.job_id))]];
}

export function jobGroups(job: Job, total: number, now = Date.now() / 1000): MenuGroups {
  const open = item("open", ScrollText, "Open its page", "Its log, stages and all its details",
                    () => go(jobHref(job)));
  if (job.kind === "runner") return runnerGroups(job, total, open, now);
  if (job.kind === "hold") return holdGroups(job, total);
  if (job.kind === "upgrade") {
    return [moves(job, total), [open],
            [item("cancel", X, job.job === "restart" ? "Cancel restart" : "Cancel upgrade",
                  job.job === "restart" ? "Takes it out of line; nothing is restarted"
                    : "Takes it out of line; the machine stays as it is",
                  () => cancelJob(job.job_id), {})]];
  }
  const running = RUNNING.has(job.state);
  const hold = job.paused
    ? item("resume", Play, "Resume", running ? "Goes on where it stopped" : "Can start again, in its place",
           control(job, "resume"))
    : running
      ? item("freeze", Snowflake, "Freeze", "Stops it where it is, containers too; nothing is lost", control(job, "pause"))
      : item("pause", Pause, "Pause", "Keeps its place in line but does not start", control(job, "pause"));
  const soon = sooner(job, now);
  const boost = job.boost
    ? item("calm", Minus, "End boost", "Shares the machine again", control(job, "normal"))
    : item("boost", Zap, "Boost", running ? BOOST_RUNNING : soon.boost ?? "Goes first, then gets its machine to itself",
           boostIt(job));
  const first = soon.boost ? [[boost, ...soon.items]] : soon.items.length ? [soon.items] : [];
  return [...first, [hold], inLine(job, total), soon.boost ? [lightItem(job), open] : [boost, lightItem(job), open],
          [cancelOf(job)]]
    .map((group) => group.filter(Boolean) as MenuItem[]);
}

const cancelOf = (job: Job) =>
  item("cancel", X, "Cancel job", "Stops it for whoever waits on it", () => cancelJob(job.job_id), {});
// All a page away from home may do to a job, and only to one its own machine sent (lib/away.ts).
export const cancelGroups = (job: Job): MenuGroups =>
  [[item("open", ScrollText, "Open its page", "Stages and the live log", () => go(jobHref(job)))], [cancelOf(job)]];

// Whether a job has anything to steer: the three dots show only then.
export function steerable(job: Job): boolean {
  const live = WAITING.has(job.state) || RUNNING.has(job.state);
  const onlyMoves = job.kind === "upgrade" && WAITING.has(job.state) && Boolean(job.position);
  const run = job.kind === "runner" && (RUNNING.has(job.state) || Boolean(job.position));
  return live && !job.cancel_requested && (job.kind === "job" || job.kind === "hold" || onlyMoves || run);
}

async function each<T>(list: T[], send: (one: T) => Promise<unknown>) {
  const results = await Promise.allSettled(list.map(send));
  const failed = results.filter((r): r is PromiseRejectedResult => r.status === "rejected");
  if (failed.length) {
    const why = failed[0].reason instanceof Error ? failed[0].reason.message : "no answer";
    throw new Error(`${failed.length} of ${list.length} not changed: ${why}`);
  }
}

// What an action on every machine or job did, said once the node has answered: the menu is closed by then.
const named = (list: Machine[]) => (list.length === 1 ? `${list[0].name} is` : `${list.length} machines are`);
async function pauseAll(list: Machine[]) {
  await each(list, (m) => controlMachine(m.name, "pause"));
  const left = list.reduce((sum, m) => sum + m.jobs.length, 0);
  say({ head: `${named(list)} paused.`,
        rest: `No new job starts.${left ? ` ${plural(left, "running job")} ${left === 1 ? "finishes" : "finish"} first.` : ""}` });
}
async function resumeAll(list: Machine[]) {
  await each(list, (m) => controlMachine(m.name, "resume"));
  say({ head: `${named(list)} taking jobs again.` });
}
async function steerAll(list: Job[], action: "pause" | "resume") {
  await each(list, (job) => controlJob(job.job_id, action));
  say({ head: `${plural(list.length, "job")} ${action === "pause" ? "frozen" : "resumed"}.` });
}

// How much of what can take jobs is paused, for the button in the header: null when nothing is.
export function pausedWord(machines: MachinesPanel | null): string | null {
  const rows = (machines?.machines ?? []).filter((m) => m.state !== "offline");
  const held = rows.filter((m) => m.state === "draining").length;
  return !held ? null : held === rows.length ? "Paused" : `${held} of ${rows.length} paused`;
}

// "Queue actions": every machine and every job at once.
export function queueGroups(snapshot: QueueSnapshot | null, machines: MachinesPanel | null): MenuGroups {
  const jobs = [...(snapshot?.running ?? []), ...(snapshot?.queued ?? [])]
    .filter((job) => job.kind === "job" && !job.cancel_requested);
  const toFreeze = jobs.filter((job) => RUNNING.has(job.state) && !job.paused);
  const paused = jobs.filter((job) => job.paused);
  const rows = (machines?.machines ?? []).filter((m) => m.state !== "offline");
  const taking = rows.filter((m) => m.state !== "draining"), held = rows.filter((m) => m.state === "draining");
  return [
    [taking.length && doing("Pausing", item("pause-machines", Pause, "Pause all machines", "No new job starts; what runs finishes",
                           () => pauseAll(taking))),
     held.length && doing("Resuming", item("resume-machines", Play, "Resume all machines",
                         held.length === 1 ? "The machine takes jobs again" : `${held.length} machines take jobs again`,
                         () => resumeAll(held)))],
    [toFreeze.length && doing("Freezing", item("freeze-jobs", Snowflake, `Freeze ${plural(toFreeze.length, "running job")}`,
                             "Each stops where it is; nothing is lost",
                             () => steerAll(toFreeze, "pause"))),
     paused.length && doing("Resuming", item("resume-jobs", Play, `Resume ${plural(paused.length, "paused job")}`,
                           "Frozen ones go on, paused ones can start",
                           () => steerAll(paused, "resume")))],
  ].map((group) => group.filter(Boolean) as MenuItem[]);
}
