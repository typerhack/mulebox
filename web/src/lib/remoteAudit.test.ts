import { describe, expect, it } from "vitest";

import { auditTime, auditWords, isRefused, type AuditEntry } from "./remoteAudit";
import { GB, changeOf, raises, shown } from "./remoteLimits";
import type { Limits } from "./remote";

const NOW = 1_800_000_000;
const line = (more: Partial<AuditEntry>): AuditEntry => ({ at: NOW - 60, event: "request", log: "requests", ...more });

describe("the audit log's sentences", () => {
  it("says a request's who, what and verdict, with the error code in mono", () => {
    expect(auditWords(line({ device: "alice-laptop", op: "rpc", message: "submit", project: "example-app", digest: "9c41e07a5d2b", outcome: "done", exit: 0 }), NOW))
      .toEqual({ who: "alice-laptop", what: "Sent a job for `example-app`, snapshot `9c41e07a`", verdict: "allowed", says: "Allowed" });
    expect(auditWords(line({ device: "alice-mini", op: "rpc", outcome: "refused", error: "remote.not_allowed" }), NOW))
      .toMatchObject({ what: "Sent a request", verdict: "refused", says: "Refused (`remote.not_allowed`)" });
    expect(auditWords(line({ device: "alice-mini", op: "rpc", message: "logs", outcome: "done", exit: 1 }), NOW).says).toBe("Allowed, ended with exit 1");
  });

  it("names a request by its message or by what its stream moves, never as a bare `rpc`", () => {
    const what = (more: Partial<AuditEntry>) => auditWords(line({ outcome: "done", ...more }), NOW).what;
    expect(what({ op: "rpc", message: "queue" })).toBe("Read the queue");
    expect(what({ op: "rpc-download-resume" })).toBe("Fetched part of a job's files");
    expect(what({ op: "rpc-upload-delta", project: "example-app" })).toBe("Uploaded the changes since a snapshot for `example-app`");
    expect(what({ op: "rpc", message: "upgrade" })).toBe("Asked for or followed an upgrade of a node");
    expect(what({ op: "rpc", message: "something_new" })).toBe("Sent `something_new`");
    expect(what({ op: "rpc-something-new" })).toBe("Opened `rpc-something-new`");
  });

  it("says sessions and the pairing log's changes", () => {
    expect(auditWords(line({ event: "upgrade_asked", log: "pairing", device: "alice-laptop", detail: "upgrade build-1 to 1.160.0" }), NOW).what)
      .toBe("Asked from away to upgrade build-1 to 1.160.0, with a code");
    expect(auditWords(line({ event: "session_open", device: "alice-laptop", from: "203.0.113.24" }), NOW).what).toBe("Connected from `203.0.113.24`");
    expect(auditWords(line({ event: "session_end", device: "alice-laptop", error: "closed" }), NOW)).toMatchObject({ verdict: "noted", says: "Ended: closed" });
    expect(auditWords(line({ event: "revoked", log: "pairing", device: "alice-old", by: "the owner on the dashboard" }), NOW))
      .toMatchObject({ who: "the owner on the dashboard", what: "Revoked `alice-old`", verdict: "allowed" });
    expect(auditWords(line({ event: "limits_set", log: "pairing", by: "x", detail: '{"uploads":3,"upload_bytes":4294967296}' }), NOW).what)
      .toBe("Set the limits: uploads at once 3, size of one upload 4 GB");
    expect(auditWords(line({ event: "compose_set", log: "pairing", device: "d", detail: "compose from away: a, b" }), NOW).what)
      .toBe("Set the compose projects of `d`: `a`, `b`");
    expect(auditWords(line({ event: "code_wrong", log: "pairing", by: "x" }), NOW)).toMatchObject({ verdict: "refused", says: "Refused (`remote.code_wrong`)" });
    expect(auditWords(line({ event: "two_factor_key_wrong", log: "pairing", by: "x" }), NOW)).toMatchObject({ verdict: "refused", says: "Refused (`remote.setup_key_wrong`)" });
    expect(auditWords(line({ event: "something_new", log: "pairing" }), NOW)).toMatchObject({ who: "the gateway", what: "something new" });
  });

  it("filters refusals: refused or broken requests, refused sessions, wrong codes", () => {
    const lines = [line({ outcome: "done" }), line({ outcome: "refused" }), line({ outcome: "broken" }), line({ event: "session_refused" }),
                   line({ event: "locked_out", log: "pairing" }), line({ event: "away_on", log: "pairing" })];
    expect(lines.map(isRefused)).toEqual([false, true, true, true, true, false]);
  });

  it("gives today's time with seconds, an older one with its day", () => {
    const noon = new Date(2027, 0, 15, 12, 0, 0).getTime() / 1000;
    expect(auditTime(noon - 5, noon)).toMatch(/^11:59:55/);
    expect(auditTime(noon - 3 * 86400, noon)).not.toMatch(/:\d\d:\d\d/);
  });
});

describe("the limits' changes", () => {
  const limits: Limits = { sessions: 8, uploads: 2, upload_bytes: 2 * GB, watches: 8, queued_jobs: 20 };
  it("sends only what changed, the size in bytes, and asks a code only for a raise", () => {
    expect(shown(limits, "upload_bytes")).toBe(2);
    expect(changeOf(limits, { sessions: 8, upload_bytes: 4 })).toEqual({ upload_bytes: 4 * GB });
    expect(raises(limits, changeOf(limits, { upload_bytes: 4 }))).toBe(true);
    expect(raises(limits, changeOf(limits, { uploads: 1, watches: 4 }))).toBe(false);
    expect(raises(limits, changeOf(limits, { uploads: 1, queued_jobs: 21 }))).toBe(true);
    expect(changeOf(limits, {})).toEqual({});
  });
});
