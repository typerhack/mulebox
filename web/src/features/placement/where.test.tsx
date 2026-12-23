import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Job, NodePick } from "../../lib/types";
import { pickAsks, whereLine } from "../../lib/where";
import { queueStore } from "../../state/live";
import { answeredStore } from "../../state/pickAnswers";
import { toastStore } from "../../state/notices";
import { TipProvider } from "../../ui/Tip";
import { WaitRow } from "../jobs/WaitRow";
import { pickNotices } from "./pickNotices";
import { usePickAsks } from "../../state/pickAnswers";

const pick = (more: Partial<NodePick> = {}): NodePick =>
  ({ node: "office-1", only: false, state: "waiting", why: "needs Safari 18", by: { agent: "Claude Code" }, at: 100.25, ...more });
const job = (more: Partial<Job> = {}): Job =>
  ({ job_id: "job-1", project: "shop", job: "check", kind: "job", state: "queued", position: 1, ...more });
const said = (one: Job) => { const line = whereLine(one); return line && `${line.before}${line.node}${line.after}`; };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); queueStore.set({ snapshot: null, at: 0 }); answeredStore.set(new Set()); toastStore.set([]); });

describe("a job's line on where it goes", () => {
  it("says why the node that runs it took it, or who chose it", () => {
    const runs = { state: "running", worker: "office-1" };
    expect(said(job({ ...runs, placed: { node: "office-1", why: "no node before it could start it within 5m" } })))
      .toBe("office-1: no node before it could start it within 5m");
    expect(said(job({ ...runs, pick: pick({ state: "in_force" }) }))).toBe("office-1, chosen by Claude Code: needs Safari 18");
  });

  it("says nothing with nothing to say, or for a pick that did not decide", () => {
    expect(said(job())).toBeNull();
    expect(said(job({ state: "running", worker: "home-1", pick: pick() }))).toBeNull();
    expect(said(job({ pick: pick({ state: "declined" }) }))).toBeNull();
  });

  it("tells a waiting job's own node from the one it tries first", () => {
    expect(said(job({ pick: pick({ state: "in_force", only: true }) }))).toBe("Waits for office-1, chosen by Claude Code: needs Safari 18");
    expect(said(job({ pick: pick({ state: "in_force", by: { person: "alice" }, why: null }) }))).toBe("Goes first to office-1, chosen by alice");
  });

  it("leads from a waiting row to the answer", () => {
    render(<TipProvider><ol><WaitRow job={job({ pick: pick() })} total={1} machineCount={2} /></ol></TipProvider>);
    expect(screen.getByText(/Claude Code wants/).textContent).toContain("office-1: needs Safari 18");
    expect(screen.getByRole("link", { name: "Answer it" })).toBeTruthy();
  });
});

const Asks = () => <>{pickNotices(usePickAsks()).map((notice) => <div key={notice.id}>{notice.content}</div>)}</>;
function lay(queued: Job[], answer: () => Response) {
  tokenStore.set("token");
  queueStore.set({ at: 0, snapshot: { now: 0, running: [], queued, recent: [] } });
  const sent: [string, unknown][] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method !== "POST") return new Response(JSON.stringify({ action_token: "token" }));
    sent.push([url, JSON.parse(String(init.body))]);
    return answer();
  }));
  render(<Asks />);
  return sent;
}

describe("an agent's pick to answer", () => {
  it("is one for a sharded job, answered for each shard as it was seen", async () => {
    const shards = ["a", "b"].map((id, n) => job({ job_id: id, group: "grp-1", pick: pick({ at: 100 + n }) }));
    expect(pickAsks(shards)).toHaveLength(1);
    const sent = lay(shards, () => new Response("{}"));
    fireEvent.click(screen.getByRole("button", { name: "Approve office-1" }));
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
    expect(sent).toEqual([["/api/jobs/a/node", { answer: "approve", at: 100 }], ["/api/jobs/b/node", { answer: "approve", at: 101 }]]);
    expect(toastStore.get()[0].rest).toBe("shop / check goes first to office-1.");
  });

  it("stays, with the coordinator's words, when it was refused", async () => {
    lay([job({ pick: pick() })], () => new Response("another node was picked since\n", { status: 409 }));
    fireEvent.click(screen.getByRole("button", { name: "Decline" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Not answered. another node was picked since");
    expect(screen.getByRole("button", { name: "Decline" })).toBeTruthy();
  });
});
