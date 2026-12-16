import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { GB, report } from "../../lib/storage.testing";
import { TipProvider } from "../../ui/Tip";
import { OtherRows } from "./OtherRows";

afterEach(cleanup);

const show = (shown = report()) => render(<TipProvider><OtherRows report={shown} /></TipProvider>);

describe("what a node holds beside its branch folders", () => {
  it("lists the checkout copies under the runners, with their size, when the node has some", () => {
    const copies = report();
    copies.shared = { ...copies.shared, checkout_copies: 1.5 * GB };
    copies.paths = { ...copies.paths, checkout_copies: "/home/alice/.mulebox/runners/_mirrors" };
    show(copies);
    const row = screen.getByText("Checkout copies").closest(".keep-row") as HTMLElement;
    expect(row.textContent).toContain("1.5 GB");
    expect(row.textContent).toContain("fetches only what changed");
    expect(screen.getByText("Runners and jobs").parentElement?.textContent).toContain("6.0 GB");
  });

  it("shows no such row for a node without copies, or one older than them", () => {
    show();
    expect(screen.queryByText("Checkout copies")).toBeNull();
  });
});
