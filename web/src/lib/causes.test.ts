import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import type { Conn, Health } from "../state/live";
import { causeOf, LOCK_SHUT } from "./causes";

const at = { node: "build-1", device: "alice-pc" };
const lost: Conn = { state: "lost", text: "Reconnecting", gone: false };
const gone: Conn = { ...lost, gone: true };
const away = (health: Health) => causeOf(lost, { ok: true, problem: "through the relay: no", ...health }, false, at);

describe("why a page has nothing to show", () => {
  it("covers no queue it has, and waits while nothing is known", () => {
    expect(causeOf(gone, {}, true, null)).toBeNull();
    expect(causeOf({ state: "connecting", text: "" }, {}, false, null)).toBeNull();
    expect(causeOf({ state: "lost", text: "" }, {}, false, null)).toBeNull();
    expect(causeOf(lost, { ok: true, problem: null }, false, at)).toBeNull();
  });

  it.each([
    [{ problem_code: "remote.away_off", relay: "off" }, "The relay is off", undefined],
    [{ problem_code: "remote.away_off", problem: `through the relay: ${LOCK_SHUT}` }, "Away mode is off", "mulebox away on"],
    [{ problem_code: "remote.away_off" }, "build-1 cannot be reached", "mulebox away on"],
    [{ problem_code: "relay.unreachable" }, "The relay does not answer", "mulebox relay status"],
    [{ problem_code: "relay.unreachable", relay: "on" }, "The relay cannot be reached from here", undefined],
    [{ problem_code: "relay.refused" }, "The relay refused the connection", "mulebox relay status"],
    [{ problem_code: "remote.entry_down" }, "mulebox does not answer on build-1", "mulebox status"],
    [{ problem_code: "remote.revoked" }, "This machine was revoked", "mulebox remote pair"],
    [{ problem_code: "remote.gateway_old" }, "build-1 has an older mulebox", "mulebox remote upgrade"],
    [{ problem_code: null }, "build-1 cannot be reached", undefined],
    [{ problem_code: "remote.away_off", standing: "updating" }, "Updating", undefined],
  ])("from away, %o", (health, title, command) => {
    expect(away(health)).toMatchObject({ title });
    expect(away(health)?.command).toBe(command);
  });

  it("leads to the relay's switch where this machine has ssh to its VPS, and keeps the command where not", () => {
    expect(away({ problem_code: "remote.away_off", relay: "off" })?.relay).toBe("Start the relay");
    expect(away({ problem_code: "remote.away_off", vps: true })).toMatchObject({ relay: "Look at the relay" });
    expect(away({ problem_code: "remote.away_off", vps: false })).toMatchObject({ command: "mulebox away on" });
    expect(away({ problem_code: "remote.away_off", relay: "on", vps: true })?.relay).toBeUndefined();
  });

  it("names both reasons where the relay's answer leaves two", () => {
    expect(away({ problem_code: "remote.away_off" })?.say.join(" ")).toMatch(/away mode is off, or the relay is stopped/);
    expect(away({ problem_code: "remote.away_off", relay: "on" })?.say.join(" ")).toMatch(/away mode is off, or build-1 is off or has no internet/);
  });

  it("at home: ended, off, updating, or a queue that cannot be read", () => {
    expect(causeOf(gone, {}, false, null)?.command).toBe("mulebox service restart dashboard");
    expect(causeOf(gone, {}, false, at)?.title).toBe("This page has closed");
    expect(causeOf(lost, { ok: true, standing: "off" }, false, null)?.command).toBe("mulebox on");
    expect(causeOf(lost, { ok: true, standing: "updating" }, false, null)?.scene).toBe("updating");
    expect(causeOf(lost, { ok: true }, false, null)?.scene).toBe("broken");
  });

  it("knows the gateway's lock by the words the gateway still uses", () => {
    expect(readFileSync(join(process.cwd(), "../crates/mulebox-gateway/src/serve/state.rs"), "utf-8")).toContain(LOCK_SHUT);
  });
});
