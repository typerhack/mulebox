import { expect, test } from "vitest";
import type { Change } from "./asks";
import { entry } from "./asksText";

test("a changed order of nodes reads as an order, from whoever changed it", () => {
  const change = { id: "chg-1", node: null, setting: "node_order", how: "placement", asked: null, at: 1, in_force_at: null,
                   undo_of: null, undoable: false, by: "device alice-laptop", old: null,
                   new: { system: "linux", steps: [["home-1", 30], ["home-2", 45], ["office-1", 300]] } } as unknown as Change;
  expect(entry(change)).toMatchObject({
    title: "Linux jobs go to home-1, then home-2 after 45 s, then office-1 after 5 min.", confirm: "Changed from alice-laptop.",
  });
  expect(entry({ ...change, by: "dashboard" }).confirm).toBe("Changed from the dashboard.");
});
