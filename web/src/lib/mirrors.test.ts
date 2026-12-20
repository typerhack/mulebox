// Docker mirrors' words and checks (lib/mirrors.ts): the same reasons as common/image_sources.py,
// a job's order, and what each change did.

import { describe, expect, it } from "vitest";

import { addable, changeText, normalize, orderOf, summary, whoText, type MirrorsBody } from "./mirrors";

const why = (typed: string, list: string[] = []) => {
  const found = addable(typed, list);
  return "why" in found ? found.why : null;
};

describe("an address", () => {
  it("is kept as the node keeps it", () => {
    expect(normalize("HTTPS://Mirror.Example.com:5000/hub/")).toEqual({ source: "mirror.example.com:5000/hub" });
    expect(normalize("index.docker.io")).toEqual({ source: "docker.io" });
    expect(normalize("localhost:5000")).toEqual({ source: "localhost:5000" });
  });

  it("is refused for what the node refuses, with why", () => {
    expect(why("http://mirror.example.com")).toMatch(/https only/);
    expect(why("mirror example.com")).toBe("An address has no spaces.");
    expect(why("mirror")).toMatch(/Not a registry address/);
    expect(why("mirror.example.com:99999")).toMatch(/Not a registry address/);
    expect(why("mirror.example.com/Hub!")).toMatch(/must be a path/);
    expect(why("a".repeat(201))).toMatch(/at most 200/);
    expect(why("")).toBe("");
  });

  it("is added once, to a list of at most ten", () => {
    expect(why("Docker.io", ["mirror.example.com", "docker.io"])).toBe("Already in this list, at 2.");
    const full = Array.from({ length: 10 }, (_, i) => `m${i}.example.com`);
    expect(why("new.example.com", full)).toMatch(/at most 10/);
    expect(addable("new.example.com", ["docker.io"])).toEqual({ source: "new.example.com" });
  });
});

describe("the lists", () => {
  it("give a job its project's own sources, then every node's it does not name", () => {
    expect(orderOf(["registry.example.net", "docker.io"], ["docker.io", "mirror.example.com"]))
      .toEqual(["registry.example.net", "docker.io", "mirror.example.com"]);
  });

  it("say the category's state", () => {
    const body = { node: ["docker.io"] } as MirrorsBody;
    expect(summary(body, ["docker.io"], 0)).toBe("Docker Hub alone");
    expect(summary(body, ["docker.io", "mirror.example.com"], 2)).toBe("1 mirror, 2 project lists");
    expect(summary(body, ["mirror.example.com"], 0)).toBe("1 mirror, no Docker Hub, 0 project lists");
    expect(summary(null, null, 0)).toBe("Reading");
  });
});

describe("a change", () => {
  const at = 1_000;
  it("says what it did from the list before it", () => {
    expect(changeText({ project: null, sources: ["docker.io", "mirror.example.com"], at }, undefined))
      .toBe("Added `mirror.example.com` to every node's list, at 2");
    expect(changeText({ project: null, sources: ["mirror.example.com", "docker.io"], at },
      { project: null, sources: ["docker.io", "mirror.example.com"], at })).toBe("Moved `mirror.example.com` to 1 in every node's list");
    expect(changeText({ project: "example-app", sources: ["docker.io"], at },
      { project: "example-app", sources: ["mirror.example.com", "docker.io"], at })).toBe("Removed `mirror.example.com` from example-app's list");
    expect(changeText({ project: "example-app", sources: ["a.example.com"], at }, undefined)).toBe("Gave example-app its own list: `a.example.com`");
    expect(changeText({ project: "example-app", sources: null, at }, undefined)).toMatch(/^Took away example-app's own list/);
    expect(changeText({ project: null, sources: ["b.example.com", "a.example.com", "docker.io"], at },
      { project: null, sources: ["docker.io", "a.example.com"], at })).toBe("Set every node's list to `b.example.com`, `a.example.com`, `docker.io`");
  });

  it("names who made it", () => {
    expect(whoText({ project: null, sources: null, at, origin: "dashboard", by: { person: "the dashboard" } }).text).toBe("The owner, on the dashboard");
    expect(whoText({ project: null, sources: null, at, origin: "device dev-1", by: { agent: "Claude Code", machine: "dev-1" } }).text).toBe("Claude Code on dev-1, an agent");
    expect(whoText({ project: null, sources: null, at, origin: "owner", by: { machine: "dev-1" } })).toEqual({ kind: "terminal", text: "mulebox in a terminal on dev-1" });
  });
});
