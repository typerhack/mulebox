// What kind of run a job is (M33.14, design-system/m33/run-kinds.html, option A): its word, its
// outline icon and what it means, for History's Kind column and filter and the job page's line.
// The node names it (`run_kind`, coordinator/run_kinds.py); a node from before that gets it
// worked out here from what it already sends. Kinds are drawn in ink: a kind is not a state.

import { CircleArrowUp, Hand, ListFilter, RotateCw, ShieldCheck, Terminal, Workflow, type LucideIcon } from "lucide-react";

import { roughly } from "./format";
import type { Job, RunKind, SmartAnswer } from "./types";

export interface KindLook { kind: RunKind; word: string; Icon: LucideIcon; what: string }

export const KINDS: KindLook[] = [
  { kind: "gate", word: "Full gate", Icon: ShieldCheck, what: "A full run of the project's gate job. Its pass is the one GitHub CI trusts." },
  { kind: "related", word: "Related", Icon: ListFilter, what: "Only the tests a change reaches. Never stands for the gate." },
  { kind: "ordinary", word: "Ordinary", Icon: Terminal, what: "Any other job an agent or the owner sent, such as a build or one command." },
  { kind: "ci", word: "CI run", Icon: Workflow, what: "A GitHub Actions run on the node's runner." },
  { kind: "upgrade", word: "Upgrade", Icon: CircleArrowUp, what: "mulebox upgrading or restarting a node." },
  { kind: "hold", word: "Hold", Icon: Hand, what: "A person's hold on a node's slots. It runs nothing." },
];
const RESTART: KindLook = { kind: "upgrade", word: "Restart", Icon: RotateCw, what: "mulebox restarting its services on a node." };

export function runKind(job: Job): RunKind {
  if (job.run_kind) return job.run_kind;
  if (job.kind === "runner") return "ci";
  if (job.kind === "upgrade" || job.kind === "hold") return job.kind;
  return job.scope ? "related" : job.gate ? "gate" : "ordinary";
}

export function kindLook(job: Job): KindLook {
  const kind = runKind(job);
  if (kind === "upgrade" && job.job === "restart") return RESTART;
  return KINDS.find((look) => look.kind === kind) ?? KINDS[2];
}

// What a related run stands in for: "check" when an older client did not say.
export const fullName = (job: Job) => job.narrows ?? "check";

// The answer a smart CI run's row and page go by: the last the node gave it.
export const lastAnswer = (job: Job): SmartAnswer | null => job.smart?.at(-1) ?? null;

// The time a skip saved, "about 6m", from the gate job's usual length when the node said yes.
export const savedText = (answer: SmartAnswer) =>
  answer.usual_s ? `about ${roughly(answer.usual_s)} saved` : null;

// The short id a row shows for the job a skip rested on.
export const shortOf = (jobId: string) => jobId.slice(-6);

// Why a smart CI run ran in full, in a row's words: "no full pass of exactly these files in the
// last 24 hours" becomes "the node had no pass of these files".
export function fullWhy(why: string): string {
  if (/^no full pass/.test(why)) return "the node had no pass of these files";
  if (/^the latest run of these files failed/.test(why)) return "these files last failed on the node";
  return why.replace(/\.$/, "");
}
