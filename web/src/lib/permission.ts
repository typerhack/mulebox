// A dev machine's question to the owner (design.md, A permission asked for where the person is): may it
// run compose jobs of a project from away, or send the project's jobs at all. The node makes it from
// the certificate's name and the checked project name; every word here is the page's own.

import { ago, dayTime } from "./format";

export type PermissionKind = "compose" | "project";
export interface PermissionAsk {
  id: string;
  kind: PermissionKind;
  about: string;              // the project
  device: string;
  state: "waiting" | "allowed" | "declined" | "taken_back" | "ended";
  first_asked: number;
  last_asked: number;
  until: number;              // a waiting one ends then; after a no, it is refused till then
  job_waits: boolean;         // a command on the dev machine waits for the answer now
  known?: boolean;            // at home only: a job of the project ever ran on this node
}

// What was changed from away and not seen yet, at home (`access_news`, mulebox/dashboard/access_news.py).
export interface AccessNews {
  id: string;
  at: number;
  what: PermissionKind | "revoked" | "locked";
  about: string | null;
  device: string | null;
  fingerprint: string | null;
  by: string | null;
  away: boolean;
}

const jobsOf = { compose: "run compose jobs of", project: "send jobs of" };
export const questionOf = ({ kind, about, device }: Pick<PermissionAsk, "kind" | "about" | "device">) =>
  `Let ${device} ${jobsOf[kind]} ${about} from away?`;
export const mayNow = (kind: PermissionKind, about: string | null, device: string | null) =>
  `${device} may now ${jobsOf[kind]} ${about} from away.`;

export const meansOf = (kind: PermissionKind, node: string) => (kind === "compose"
  ? `A compose job starts the project's own containers on ${node}. From away it runs walled, with no way into your home network. It stays allowed until you take it back.`
  : `Its jobs then run on ${node}, walled, with no way into your home network. It stays allowed until you take it back. Compose jobs are a question of their own.`);

export const asked = (at: number, now: number) => { const said = ago(at, now); return said === "now" ? "just now" : said; };

// How a question that waits no more stands: what is so, then what to do.
export function standing(ask: PermissionAsk, now: number): { good: boolean; head: string; rest: string } {
  if (ask.state === "allowed") {
    return { good: true, head: "Already allowed.", rest: "There is nothing to do here. If the job did not start, tell your agent to send it again." };
  }
  if (ask.state === "declined") {
    return { good: false, head: "You said not now.",
             rest: `Nothing was allowed, and ${ask.device} is refused without asking you again until ${dayTime(ask.until, now)}. To allow it sooner, open Remote access.` };
  }
  if (ask.state === "taken_back") {
    return { good: false, head: "Taken back.", rest: "It was allowed, and is refused again. An agent that needs it asks you anew." };
  }
  return { good: false, head: "This question has ended.", rest: "Nobody answered it for 7 days, or the dev machine is trusted no more. Nothing was allowed. An agent that still needs it asks you anew." };
}

export const doneRest = (waits: boolean) => (waits
  ? "The job that waited starts by itself. There is nothing to tell your agent."
  : "Now tell your agent to send the job again.");

// Permissions of one dev machine in one row; a lock-out and a revoked machine each in their own.
export interface GivenAway { device: string; rows: AccessNews[] }
export function givenAway(news: AccessNews[]): GivenAway[] {
  const found = new Map<string, GivenAway>();
  for (const row of news) {
    if (row.what !== "compose" && row.what !== "project") continue;
    const key = row.fingerprint ?? row.device ?? "";
    const had = found.get(key) ?? { device: row.device ?? "A dev machine", rows: [] };
    had.rows.push(row);
    found.set(key, had);
  }
  return [...found.values()];
}
