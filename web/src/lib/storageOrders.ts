// The orders the Storage page sends to the nodes (docs/interfaces-m2.md, `/api/storage/remove`,
// `/api/storage/sweep`): each is asked once, then read until every node answered.

import { getJson, post } from "./api";

export interface Answer { node: string; output: string | null; exit_code: number | null; answered: boolean; lost: boolean }
interface Order { group: string; done: boolean; answers?: Answer[]; nodes?: string[]; offline?: string[] }
const POLL_MS = 1000, POLLS = 320;  // a node answers within seconds; the coordinator gives up after 5 minutes
type Wait = (ms: number) => Promise<void>;
const pause: Wait = (ms) => new Promise<void>((done) => setTimeout(done, ms));

// An order to the nodes, read until every node answered.
async function follow(first: Order, wait: Wait): Promise<Order> {
  let reply = first;
  for (let turn = 0; !reply.done && turn < POLLS; turn += 1) {
    await wait(POLL_MS);
    reply = { ...reply, ...await getJson<Order>(`/api/storage/remove/${encodeURIComponent(reply.group)}`) };
  }
  return reply;
}

// Remove a project's folders, or one branch's, on every node, as `mulebox project reset --yes`.
// Resolves with what went wrong on a node, in words (none when every node asked did it), and
// the nodes that were offline and so were never asked: whether that matters is the caller's to
// say, as only it knows which nodes hold the thing (state/storage.ts, removeFolders).
export interface Removal { problems: string[]; offline: string[] }
export async function sendRemove(project: string, branch: string | null, wait: Wait = pause): Promise<Removal> {
  const reply = await follow(await post<Order>("/api/storage/remove", { project, ...(branch ? { branch } : {}) }), wait);
  const answers = reply.answers ?? [];
  return { offline: reply.offline ?? [], problems: [
    ...answers.filter((a) => a.lost).map((a) => `${a.node} did not answer.`),
    ...answers.filter((a) => a.answered && a.exit_code).map((a) => `${a.node}: ${(a.output ?? "").trim().split("\n").pop() || "it failed"}`),
    ...(reply.done ? [] : ["The nodes have not all answered yet."]),
  ] };
}

// The cleanup now on one node, Docker too, as `mulebox storage clean`: each node's own answer.
export interface SweepAnswer { node: string; ok: boolean; text: string }
export async function sendSweep(node: string, wait: Wait = pause): Promise<SweepAnswer[]> {
  const reply = await follow(await post<Order>("/api/storage/sweep", { node, docker: true }), wait);
  const answers: SweepAnswer[] = (reply.answers ?? []).map((a) => ({
    node: a.node, ok: a.answered && !a.exit_code,
    text: a.lost ? "did not answer" : !a.answered ? "has not answered yet" : (a.output ?? "").trim() || (a.exit_code ? "it failed" : "done"),
  }));
  return [...answers, ...(reply.offline ?? []).map((name) => ({ node: name, ok: false, text: "is offline" }))];
}
