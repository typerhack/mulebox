import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { waitReason } from "../../lib/lanes";
import type { Job } from "../../lib/types";
import { AheadLine } from "./AheadLine";

afterEach(cleanup);

const ahead = (state: string, text: string, download: object | null = null) =>
  ({ job_id: "job-1", project: "example-app", job: "e2e", state: "queued", kind: "job", waiting_for: text, ahead: { state, text, download } }) as unknown as Job;

describe("a waiting job's download", () => {
  it("says what it downloads and how far, and that it then moves to a slot", () => {
    render(<AheadLine job={ahead("downloading", "downloading", { what: "browser", name: "Chromium", done_bytes: 50e6, total_bytes: 100e6, rate_bytes_s: 1e6 })} />);
    expect(screen.getByText(/moves to a slot when ready/).textContent).toBe("Downloading Chromium, moves to a slot when ready");
    expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("50");
  });

  it("says it with no figures yet, without a meter", () => {
    render(<AheadLine job={ahead("downloading", "downloading")} />);
    expect(screen.getByText(/moves to a slot when ready/)).toBeTruthy();
    expect(screen.queryByRole("meter")).toBeNull();
  });

  it("says that a step with no amount goes on, and what it said last", () => {
    render(<AheadLine job={ahead("downloading", "downloading", { what: "step", quiet_s: 125, last_line: "Fetching the list" })} />);
    expect(screen.getByText("No amount given, last output 2m 05s ago")).toBeTruthy();
    expect(screen.getByText("Fetching the list")).toBeTruthy();
    expect(screen.queryByRole("meter")).toBeNull();
  });

  it("gives the coordinator's words once it is ready, and the reason is not said twice", () => {
    const row = ahead("ready", "downloaded, ready for a slot");
    render(<AheadLine job={row} />);
    expect(screen.getByText("downloaded, ready for a slot")).toBeTruthy();
    expect(waitReason(row, 1)).toBeNull();
    expect(waitReason({ ...row, waiting_for: "paused" }, 1)).toBe("paused");
  });
});
