// The short reasons on a waiting row: the rule that put it where it stands, each with its
// icon, in the coordinator's words (coordinator/line_why.py; docs/design.md, Order of the line,
// Order modes and the quick lane). The server's full sentence is the row's tooltip.

import { ArrowDown, Bot, CircleDashed, Clock, Cog, Flag, GitBranch, Hand, Hourglass, Rabbit, Repeat, StepForward, Timer,
         Workflow, Zap, type LucideIcon } from "lucide-react";

import { roughly, shortId } from "./format";
import { WORDS, levelName } from "./order";
import type { Job, Order, OrderPart } from "./types";

export interface Place { Icon: LucideIcon; text: string }

const LANE_RUNS = 3;  // the past runs the lane needs (coordinator/usual.py, MIN_RUNS)
const PASSED = "a quick job took a slot ahead of it once; the next free slot is its";

const waited = (minutes: number) =>
  (minutes >= 60 ? `${Math.floor(minutes / 60)}h${minutes % 60 ? ` ${minutes % 60}m` : ""}` : `${minutes}m`);
// A short length to the second, as the coordinator says it (line_why.py, seconds).
const brief = (seconds: number) => (seconds < 100 ? `${Math.round(seconds)}s` : roughly(seconds));

function partText(part: OrderPart, words: Record<string, number>): string {
  const word = levelName(part.level, words);
  if (part.rule === "project") return `project ${word}`;
  if (part.rule === "github") return `GitHub runs ${word}`;
  if (part.rule === "waited") return `waited ${waited(part.over ?? part.minutes ?? 0)} or more`;
  return `${part.rule} ${part.name ?? ""} ${word}`.replace(/\s+/g, " ");
}

function partIcon(part: OrderPart): LucideIcon {
  if (part.rule === "project") return part.level < 0 ? ArrowDown : Flag;
  if (part.rule === "branch") return GitBranch;
  if (part.rule === "waited") return Hourglass;
  return Workflow;
}

// Who moved or boosted a row, in the coordinator's words (line_why.py, who_text): an agent by
// name with the agent's icon, the dashboard or a person with the hand; a node older than 1.110.3
// says no who, so by hand.
function whoOf(moved: Order["moved"]): { Icon: LucideIcon; who: string } {
  if (moved?.by === "agent") return { Icon: Bot, who: `by ${moved.agent ?? "an agent"}` };
  return { Icon: Hand, who: moved?.by === "dashboard" ? "on the dashboard" : "by hand" };
}

function movedPlace(job: Job): Place {
  const moved = job.order?.moved, side = moved?.side ?? job.moved;
  // An upgrade goes first because mulebox sends it so, not by anyone's hand.
  if (side === "front" && job.kind === "upgrade") return { Icon: Cog, text: "an upgrade, sent to go first" };
  const { Icon, who } = whoOf(moved);
  if (moved?.boost || job.boost) {
    return { Icon: moved?.by === "agent" ? Bot : Zap, text: side === "front" ? `boosted ${who}, goes first` : `boosted ${who}` };
  }
  if (side === "front") return { Icon, text: `moved to the front ${who}` };
  const other = moved?.job_id ? shortId({ job_id: moved.job_id }) : null;
  if (!other || (side !== "before" && side !== "after")) return { Icon, text: `placed ${who}` };
  const where = side === "before" ? "ahead of" : "behind";
  return { Icon, text: moved?.in_line === false ? `moved ${who}, in the place ${where} ${other}, which has left the line`
                                                 : `moved ${who}, just ${where} ${other}` };
}

// Where the quick lane puts a row. A quick row and one passed once lead; a row that is not
// quick says so only where the owner would expect it to be: one with no or too little history,
// and one that is usually short but ran long once. A 12 minute job gets no such line.
function lanePlace(order: Order, beside: boolean): { lead?: Place; note?: Place } {
  if (order.passed) return { lead: { Icon: StepForward, text: PASSED } };
  const usual = typeof order.usual_s === "number" ? order.usual_s : null;
  if (order.quick) {
    return { lead: { Icon: Rabbit, text: `quick lane${usual === null ? "" : `: usually ${brief(usual)}`}${beside ? ", runs beside others" : ""}` } };
  }
  const runs = order.runs ?? 0;
  if (order.workflow_unknown) return { note: { Icon: Timer, text: "not quick: its runner names no workflow" } };
  if (!runs) return { note: { Icon: CircleDashed, text: "no usual length yet" } };
  if (runs < LANE_RUNS) return { note: { Icon: Timer, text: `not quick yet: ${runs} past ${runs === 1 ? "run" : "runs"}, the lane needs ${LANE_RUNS}` } };
  const short = usual !== null && typeof order.limit_s === "number" && usual < order.limit_s;
  return short && typeof order.longest_s === "number"
    ? { note: { Icon: Timer, text: `not quick: took ${brief(order.longest_s)} once in its last ${runs} runs` } } : {};
}

// The reasons on a waiting row, strongest first. None with the defaults and nothing moved, when
// the server sends no reason. `beside`: the quick place is in force, so a quick job may run
// beside full slots.
export function placeBits(job: Job, words: Record<string, number> = WORDS, beside = false): Place[] {
  const order = job.order;
  if (!order) return job.place_reason ? [{ Icon: Clock, text: job.place_reason }] : [];
  if (order.moved || order.by_hand || job.moved) return [movedPlace(job)];
  const bits: Place[] = [];
  const parts = (order.levels ?? []).filter((part) => part.level);
  if (parts.length) {
    const level = order.level ?? parts.reduce((sum, part) => sum + part.level, 0);
    const lead = [...parts].sort((a, b) => Math.abs(b.level) - Math.abs(a.level))
      .find((part) => !level || Math.sign(part.level) === Math.sign(level)) ?? parts[0];
    const side = level > 0 ? "ahead" : level < 0 ? "behind" : "level 0";
    bits.push({ Icon: partIcon(lead), text: `${side}: ${parts.map((part) => partText(part, words)).join(", ")}` });
  }
  const lane = "quick" in order ? lanePlace(order, beside) : null;
  if (lane?.lead) bits.push(lane.lead);
  if (typeof order.turn === "number") bits.push({ Icon: Repeat, text: `fair turn ${order.turn}` });
  if (!lane && "usual_s" in order) {
    bits.push({ Icon: Timer, text: typeof order.usual_s === "number" ? `usually ${roughly(order.usual_s)}`
      : typeof order.counted_as_s === "number" ? `no usual length yet, counted as ${roughly(order.counted_as_s)}`
        : "no usual length yet" });
  }
  if (!bits.length) bits.push({ Icon: Clock, text: "in order of arrival" });
  if (lane?.note) bits.push(lane.note);
  return bits;
}
