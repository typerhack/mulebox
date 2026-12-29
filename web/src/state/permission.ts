// The questions of dev machines away from home, answered here (features/permission/). The page sends a
// question's id, the answer and the code, once; what the question is about, and whether it is allowed, the
// server reads itself. A question's own page is read when it opens and again when the live panel
// says that it moved: nothing is polled.

import { useCallback, useEffect, useState } from "react";

import { ApiError, getJson, post, problemText } from "../lib/api";
import type { AccessNews, PermissionAsk } from "../lib/permission";
import { createStore, useStore } from "../lib/store";
import { useMachines } from "./live";
import { refusal } from "./remote";

const doneHere = createStore<ReadonlySet<string>>(new Set());   // answered or seen here, until the node says so too
const done = (ids: string[]) => doneHere.set((had) => new Set([...had, ...ids]));

export function usePermissionAsks(): PermissionAsk[] {
  const over = useStore(doneHere);
  return (useMachines()?.permission_asks ?? []).filter((one) => !over.has(one.id));
}
export function useAccessNews(): AccessNews[] {
  const over = useStore(doneHere);
  return (useMachines()?.access_news ?? []).filter((one) => !over.has(one.id));
}
export const dropAnswered = (id: string) => done([id]);

export interface OneAsk { ask: PermissionAsk | null; gone: boolean; problem: string | null; look: () => void }
export function usePermissionAsk(id: string): OneAsk {
  const live = useMachines()?.permission_asks?.find((one) => one.id === id);
  const moved = live ? `${live.state} ${live.job_waits} ${live.last_asked}` : "";
  const [read, setRead] = useState<Omit<OneAsk, "look">>({ ask: null, gone: false, problem: null });
  const look = useCallback(() => {
    getJson<PermissionAsk>(`/api/permission?id=${encodeURIComponent(id)}`).then(
      (ask) => setRead({ ask, gone: false, problem: null }),
      (failure: unknown) => setRead((had) => (failure instanceof ApiError && failure.status === 404
        ? { ask: null, gone: true, problem: null } : { ...had, problem: refusal(failure) })));
  }, [id]);
  useEffect(() => { look(); }, [look, moved]);
  return { ...read, look };
}

// The question as it stands after the answer, or the refusal in the gateway's words.
export async function answerPermission(id: string, answer: "allow" | "not_now", code?: string): Promise<PermissionAsk | string> {
  try {
    return await post<PermissionAsk>("/api/permission", { id, answer, ...(code ? { code } : {}) });
  } catch (failure) {
    const said = refusal(failure);
    return said === problemText(null) ? `${said} Reload the page to see whether it was allowed.` : said;
  }
}

async function sent(url: string, body: unknown): Promise<string | null> {
  try { await post(url, body); return null; } catch (failure) { return refusal(failure); }
}

const SEEN_AT_ONCE = 50;   // what the server takes in one request
export async function markSeen(ids: string[]): Promise<string | null> {
  for (let at = 0; at < ids.length; at += SEEN_AT_ONCE) {
    const some = ids.slice(at, at + SEEN_AT_ONCE), problem = await sent("/api/permission/seen", { ids: some });
    if (problem) return problem;
    done(some);
  }
  return null;
}

export async function takeBack(row: AccessNews): Promise<string | null> {
  const problem = await sent("/api/permission/take", { fingerprint: row.fingerprint, kind: row.what, project: row.about });
  if (!problem) done([row.id]);
  return problem;
}
