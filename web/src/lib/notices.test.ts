import { describe, expect, it } from "vitest";

import { current, hiddenNow, nextDay, split, tally, tallyText, type NoticeFacts } from "./notices";

const at = (hour: number) => new Date(2026, 0, 5, hour).getTime() / 1000;
const notice = (more: Partial<NoticeFacts> = {}): NoticeFacts => ({ id: "n", group: "know", level: "warning", hideable: true, ...more });

describe("a hidden notice", () => {
  it("stays hidden until the next day on the viewer's clock, then comes back", () => {
    const hidden = { n: { until: nextDay(at(15)), rank: 1 } };
    expect(nextDay(at(15))).toBe(at(24));
    expect(hiddenNow(notice(), hidden, at(23))).toBe(true);
    expect(hiddenNow(notice(), hidden, at(25))).toBe(false);
    expect(current(hidden, at(25))).toEqual({});
    expect(current(hidden, at(16))).toBe(hidden);
  });

  it("comes back at once when it got worse, and never hides what may not be hidden", () => {
    const hidden = { n: { until: at(24), rank: 1 } };
    expect(hiddenNow(notice({ level: "danger" }), hidden, at(16))).toBe(false);
    expect(hiddenNow(notice({ hideable: false }), hidden, at(16))).toBe(false);
    expect(split([notice(), notice({ id: "m" })], hidden, at(16))).toEqual({ shown: [notice({ id: "m" })], put: [notice()] });
  });
});

describe("the mark's count", () => {
  it("counts what waits, not what was done, with the worst level and what stops work", () => {
    const found = tally([notice({ group: "stops", level: "danger" }), notice({ group: "answer" }), notice({ level: "calm" }),
                         notice({ group: "done", level: "calm" })]);
    expect(found).toEqual({ count: 3, stops: 1, worst: "danger" });
    expect(tallyText(found)).toBe("3 need you; 1 stops work");
    expect(tallyText(tally([notice({ level: "calm" })]))).toBe("1 needs you");
    expect(tally([notice({ group: "done", level: "calm" })])).toEqual({ count: 0, stops: 0, worst: null });
    expect(tallyText(tally([]))).toBe("Nothing waits for you");
  });
});
