import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { orderText, suggests, type OrderAsk } from "../../lib/orderAsks";
import { machinesStore } from "../../state/live";
import { useOrderAsks } from "../../state/orderAnswers";
import { EMPTY_PLACEMENT, placementStore } from "../../state/placementEdits";
import { toastStore } from "../../state/notices";
import { orderNotices } from "./OrderAskRow";

const step = (node: string, wait_s = 30, far = false) => ({ node, wait_s, far });
const NOW = [step("home-1"), step("home-2"), step("office-1", 300, true)];
let at = 0;
const ask = (more: Partial<OrderAsk> = {}): OrderAsk => ({ system: "linux", now: NOW, steps: [NOW[0], NOW[1], step("office-1", 60, true)],
  why: "shop waits behind home", by: { agent: "Claude Code", machine: "dev-1", from: "shop" }, at: at += 1, code: true, ...more });
const BODY = { systems: { linux: { chosen: false, steps: NOW.map((one) => ({ ...one, online: true, ...(one.far ? { projects: ["shop"] } : {}) })) } },
               agents: { level: "allow", never: [] }, week: { shop: { jobs: 38, on: { "office-1": 3 } } } };

afterEach(() => { cleanup(); vi.unstubAllGlobals(); tokenStore.set(undefined); machinesStore.set(null); placementStore.set(EMPTY_PLACEMENT); toastStore.set([]); });

const Notices = () => <>{orderNotices(useOrderAsks()).map((notice) => <div key={notice.id}>{notice.content}</div>)}</>;
function lay(one: OrderAsk, answer: (body: Record<string, unknown>) => Response) {
  tokenStore.set("token");
  machinesStore.set({ machines: [], total: 0, online: 0, free_slots: 0, order_asks: [one] });
  const sent: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method !== "POST") return new Response(JSON.stringify(url === "/api/placement" ? BODY : { action_token: "token" }));
    sent.push(JSON.parse(String(init.body)));
    return answer(sent[sent.length - 1]);
  }));
  render(<Notices />);
  return sent;
}
const press = (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });

describe("a suggested order in words", () => {
  it("names the one wait it changes, else another order", () => {
    expect(suggests(ask())).toBe("suggests a shorter wait before office-1");
    expect(suggests(ask({ steps: [NOW[0], NOW[1], step("office-1", 600, true)] }))).toBe("suggests a longer wait before office-1");
    expect(suggests(ask({ steps: [NOW[1], NOW[0], NOW[2]] }))).toBe("suggests another order for Linux jobs");
    expect(orderText(NOW)).toBe("home-1, after 30 s home-2, after 5 min office-1");
  });
});

describe("a suggested order to answer", () => {
  it("asks the code in place, naming the projects, and sends it once", async () => {
    const one = ask();
    const sent = lay(one, (body) => new Response(JSON.stringify(body.code ? BODY : { code_needed: "needs the code" })));
    await press("Approve");
    expect(await screen.findByText("38 jobs in the last 7 days, 3 of them on office-1")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/Six digit code/), { target: { value: "123456" } });
    await press("Approve with the code");
    await waitFor(() => expect(screen.queryByRole("button")).toBeNull());
    expect(sent).toEqual([{ answer: "approve", system: "linux", at: one.at }, { answer: "approve", system: "linux", at: one.at, code: "123456" }]);
    expect(toastStore.get()[0].rest).toBe("Linux jobs go by the new order.");
  });

  it("stays with the coordinator's words when it is refused", async () => {
    lay(ask({ code: false }), () => new Response("the order changed since this was suggested\n", { status: 409 }));
    await press("Decline");
    expect(screen.getByRole("alert").textContent).toBe("Not answered. the order changed since this was suggested");
  });
});
