import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { TipProvider } from "../../ui/Tip";
import { JobsBox } from "./JobsBox";

afterEach(cleanup);
const chosen = () => screen.getAllByRole("tab").find((tab) => tab.getAttribute("aria-selected") === "true")?.textContent;

it("opens on the queue whatever tab an earlier visit left, and keeps the one chosen while the page is open", () => {
  localStorage.setItem("mulebox-jobs-tab", "failed");
  const page = render(<TipProvider><JobsBox /></TipProvider>);
  expect(chosen()).toContain("Queue");
  fireEvent.mouseDown(screen.getByRole("tab", { name: /Failed/ }));
  fireEvent.click(screen.getByRole("tab", { name: /Failed/ }));
  page.unmount();
  render(<TipProvider><JobsBox /></TipProvider>);
  expect(chosen()).toContain("Failed");
});
