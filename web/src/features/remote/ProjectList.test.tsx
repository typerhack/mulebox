import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ProjectRow } from "../../lib/deviceProjects";
import { ProjectList } from "./ProjectList";

const row = (name: string, on = false, compose = false): ProjectRow => ({ name, on, compose, at: null, says: "never from away" });
const flip = (name: string) => act(async () => { fireEvent.click(screen.getByRole("switch", { name: (said) => said.replace(/:\s*/, ": ") === name })); });
const typeCode = (code: string) => fireEvent.change(screen.getByRole("textbox", { name: /code/i }), { target: { value: code } });
const press = (name: string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });
afterEach(cleanup);

describe("a device's projects with their switches", () => {
  it("lets several be turned on with one code at home, and one a code from away", async () => {
    const on = vi.fn(async () => null);
    const rows = [row("api"), row("app")];
    const { rerender } = render(<ProjectList device="alice-laptop" rows={rows} use={{ on }} many />);
    await flip("api: From away"); await flip("app: From away");
    typeCode("123456"); await press("Allow 2 projects");
    expect(on).toHaveBeenLastCalledWith(["api", "app"], "123456");
    rerender(<ProjectList device="alice-laptop" rows={rows} use={{ on }} />);
    await flip("api: From away"); await flip("app: From away");
    typeCode("654321"); await press("Allow");
    expect(on).toHaveBeenLastCalledWith(["app"], "654321");
  });

  it("turns off at once, asks nothing, and says a refusal under the row", async () => {
    const off = vi.fn(async () => "the lock is shut");
    render(<ProjectList device="alice-laptop" rows={[row("api", true)]} use={{ off }} />);
    await flip("api: From away");
    expect(off).toHaveBeenCalledWith("api");
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("the lock is shut");
  });

  it("keeps the question and clears the code when it is refused", async () => {
    render(<ProjectList device="alice-laptop" rows={[row("api", true)]} use={{}} compose={{ on: async () => "that code is wrong" }} />);
    await flip("api: Compose from away");
    typeCode("111111"); await press("Allow");
    expect(screen.getByRole("alert").textContent).toContain("that code is wrong");
    expect((screen.getByRole("textbox", { name: /code/i }) as HTMLInputElement).value).toBe("");
  });

  it("has a word where there is nothing to switch, never a dead control", () => {
    render(<ProjectList device="alice-laptop" rows={[row("api"), row("app", true, true)]} use={{}} compose={{ on: async () => null }} />);
    expect(screen.queryAllByRole("switch")).toEqual([]);  // compose waits for the project, and nothing may be taken off
  });
});
