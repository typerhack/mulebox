import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import type { Job } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { MoveButtons } from "./JobMenu";

const job = (position: number): Job =>
  ({ job_id: "job-01EXAMPLEMOVE1", project: "example-app", job: "check", state: "queued", kind: "job", position, section: "queued" });

const session = () => Promise.resolve(new Response(JSON.stringify({ action_token: "tok" }), { status: 200 }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  tokenStore.set(undefined);
});

describe("the move arrows of a waiting row", () => {
  // Seen on the real dashboard: a move the server took left the job at its place (an order rule
  // put it back), and the row stayed "Moving" with its arrows off until the page was reloaded.
  it("come back once a move is answered, even when the job stays where it was", async () => {
    let answer: ((value: Response) => void) | null = null;
    vi.stubGlobal("fetch", vi.fn((url: string) => (url === "/api/session" ? session()
      : new Promise<Response>((resolve) => { answer = resolve; }))));
    tokenStore.set("tok");
    render(<TipProvider><MoveButtons job={job(4)} total={7} /></TipProvider>);
    const up = screen.getByRole("button", { name: "Move one place up" });
    fireEvent.click(up);
    expect(screen.getByRole("status").textContent).toBe("Moving");
    expect((up as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(answer).not.toBeNull());
    answer!(new Response(JSON.stringify({ state: "queued" }), { status: 200 }));
    await waitFor(() => expect(screen.queryByRole("status")).toBeNull());
    expect((screen.getByRole("button", { name: "Move one place up" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("say why when the move is refused, and stay usable", async () => {
    vi.stubGlobal("fetch", vi.fn((url: string) => (url === "/api/session" ? session()
      : Promise.resolve(new Response("the job is no longer waiting", { status: 409 })))));
    tokenStore.set("tok");
    render(<TipProvider><MoveButtons job={job(4)} total={7} /></TipProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Move one place down" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/^Not moved\./);
    expect((screen.getByRole("button", { name: "Move one place down" }) as HTMLButtonElement).disabled).toBe(false);
  });
});
