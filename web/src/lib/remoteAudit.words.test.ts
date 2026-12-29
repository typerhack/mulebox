// Every line the gateway can write has plain words in the Audit log: its lists of messages and
// streams (allow.rs) and every event it records are read from its sources, so a new one with no
// words fails here.

import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { auditWords, type AuditEntry } from "./remoteAudit";

const SRC = "../crates/mulebox-gateway/src";
const code = (path: string) => readFileSync(path, "utf-8").replace(/\/\/.*$/gm, "");
const files = readdirSync(SRC, { recursive: true, encoding: "utf-8" }).filter((name) => name.endsWith(".rs"))
  .map((name) => ({ name, text: code(`${SRC}/${name}`) }));
const what = (entry: Partial<AuditEntry>) =>
  auditWords({ at: 1_800_000_000, event: "request", log: "requests", device: "alice-laptop", outcome: "done", ...entry }, 1_800_000_100).what;

const allow = code(`${SRC}/allow.rs`);
function listed(name: string): string[] {
  const body = new RegExp(`pub const ${name}: [^=]*= &?\\[([\\s\\S]*?)\\];`).exec(allow)?.[1] ?? "";
  const constants = [...body.matchAll(/crate::(\w+)::(\w+)/g)].map(([, file, constant]) =>
    new RegExp(`const ${constant}: &str = "([^"]+)"`).exec(code(`${SRC}/${file}.rs`))![1]);
  return [...[...body.matchAll(/"([^"]+)"/g)].map((found) => found[1]), ...constants];
}

// The events of one file: the name given to `Record::new`; or, where that is a variable `event`,
// each name it is chosen from (`let (event, ...` or `let event = match`), or each name the file gives the helper that
// takes it.
function events({ name, text }: { name: string; text: string }): string[] {
  const made = [...text.matchAll(/Record::new\(\s*[^,]+,\s*("?)(\w+)"?\s*,?\s*\)/g)];
  expect(made.length, `every Record::new of ${name} is read`).toBe(text.match(/Record::new\(/g)?.length ?? 0);
  return made.flatMap(({ index, 1: quote, 2: word }) => {
    if (quote) return [word];
    const constant = new RegExp(`const ${word}: &str = "([^"]+)"`).exec(text)?.[1];
    if (constant) return [constant];
    expect(word, `the event of a Record::new in ${name}`).toBe("event");
    const chosen = Math.max(text.lastIndexOf("let (event", index), text.lastIndexOf("let event = match", index));
    if (chosen >= 0) return [...text.slice(chosen, index).matchAll(/"([a-z]+(?:_[a-z]+)+)"/g)].map((found) => found[1]);
    const helper = [...text.matchAll(/fn (\w+)\([^)]*\bevent: &/g)].map((found) => found[1])[0];
    const given = [...text.matchAll(new RegExp(`(?<!fn |::)\\b${helper}\\(([^;|]*)`, "g"))]
      .map((call) => /"([a-z]+(?:_[a-z]+)+)"/.exec(call[1])?.[1]);
    expect(given.length, `the events of ${name}`).toBeGreaterThan(0);
    given.forEach((event) => expect(event, `an event of ${name}`).toBeTruthy());
    return given as string[];
  });
}
const audited = files.filter(({ name }) => name !== "audit.rs").flatMap(events);

describe("every line the gateway can write has words", () => {
  it.each([...listed("MESSAGES"), ...listed("GATEWAY_MESSAGES"), ...listed("NODE_MESSAGES")])("message %s", (message) => {
    expect(what({ op: "rpc", message })).not.toContain("`");
  });
  it.each([...listed("OPS"), ...listed("NODE_OPS")])("stream %s", (op) => {
    expect(what({ op })).not.toContain("`");
  });
  it.each(audited)("event %s", (event) => {
    const said = what({ event, log: "pairing", outcome: undefined });
    expect(said).not.toBe(event.replaceAll("_", " "));
    expect(said).toMatch(/^[A-Z]/);
  });
  it("found the lists and the events", () => {
    expect(listed("MESSAGES")).toHaveLength(18);
    expect(listed("GATEWAY_MESSAGES")).toEqual(["remote_read", "remote_change", "relays"]);
    expect(listed("NODE_OPS")).toContain("renew");
    expect(audited).toEqual(expect.arrayContaining(["paired", "nodes_on", "nodes_off", "projects_set", "project_added", "upgrade_asked", "compose_added", "compose_taken", "project_taken",
      "code_wrong", "locked_out", "code_while_locked"]));
  });
});
