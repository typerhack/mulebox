// A running card whose cores leave out what Docker does for the job (M16.18).

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Job } from "../../lib/types";
import { TipProvider } from "../../ui/Tip";
import { JobCard } from "./JobCard";

const card = (unseen: string[] | null | undefined) => render(<TipProvider><JobCard cores={8} total={1}
  job={{ job_id: "01ABC", project: "docs-site", job: "preview", state: "running", doing: { stage: "command", cpu_pct: 20, unseen } } as Job} /></TipProvider>);

afterEach(cleanup);

describe("a card's cores", () => {
  it("say they are only a part, and what was seen", () => {
    card(["docker build"]);
    expect(screen.getByText("0.2 or more")).toBeTruthy();
    expect(screen.getByRole("meter", { name: "Cores this job uses: 0.2 or more of 8" }).className).toContain("meter-part");
    expect(screen.getByText("Not fully measured.").parentElement?.textContent)
      .toBe("Not fully measured. Docker builds images for it (seen: docker build), which mulebox cannot count. 0.2 cores is what mulebox can see.");
  });

  it("name both kinds in one sentence", () => {
    card(["docker build", "docker run"]);
    expect(screen.getByText(/It builds images and starts containers of its own \(seen: docker build, docker run\)/)).toBeTruthy();
  });

  it.each([[[]], [null], [undefined]])("stand alone with nothing seen, or nobody watching (%s)", (unseen) => {
    card(unseen);
    expect(screen.getByText("0.2")).toBeTruthy();
    expect(screen.queryByText("Not fully measured.")).toBeNull();
  });
});
