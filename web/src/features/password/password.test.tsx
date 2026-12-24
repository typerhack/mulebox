// The Password category: set with a code, change, remove and sign out, what a refusal keeps, the
// states that offer no form, and an agent's ask from the notice to the form.

import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { PASSWORD_BODY, otherReads } from "../../lib/otherReads.testing";
import { passwordWords, wrongNew, type PasswordBody } from "../../lib/password";
import { machinesStore } from "../../state/live";
import { toastStore } from "../../state/notices";
import { formStore, passwordStore } from "../../state/password";
import { EMPTY_SETTINGS, openSettings, settingsStore } from "../../state/settings";
import { node, page } from "../settings/testing";
import { passwordNotices } from "./passwordNotices";

const ON: PasswordBody = { ...PASSWORD_BODY, set: true, here: true, signed_in: 3, others: 2 };
const NEW = "plum ferry tide";
let sent: { url: string; body: Record<string, string> }[] = [], body: PasswordBody, answer: () => Promise<Response>;

beforeEach(() => {
  sent = [];
  answer = () => reply({ done: "set", ended: 0 });
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") { sent.push({ url, body: JSON.parse(String(init.body)) }); return answer(); }
    return url === "/api/password" ? reply(body) : otherReads(url) ?? reply("no", 404);
  }));
});
afterEach(() => {
  cleanup();
  settingsStore.set(EMPTY_SETTINGS); formStore.set(null); toastStore.set([]); tokenStore.set(undefined);
  passwordStore.set({ body: null, problem: null }); vi.unstubAllGlobals();
});

function open(at: PasswordBody) {
  body = at;
  page([node("build-1")]);
  openSettings({ cat: "password" });
}
const type = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const refuse = (error: string, message: string, wait_s = 0) => () => reply(JSON.stringify({ error, message, wait_s }), 409);

test("the first password takes the code, and a refused code keeps the password typed", async () => {
  open(PASSWORD_BODY);
  fireEvent.click(await screen.findByRole("button", { name: "Set a password" }));
  type("New password", "short"); type("New password, again", "other");
  press("Set password");
  expect(screen.getByText(/Too short: 5 characters/)).toBeTruthy();
  expect(screen.getByText("Not the same as the one above.")).toBeTruthy();
  expect(screen.getByText("Type the six digits your app shows.")).toBeTruthy();
  expect(sent).toEqual([]);
  type("New password", NEW); type("New password, again", NEW); type(/^Code from/, "12a3 456");
  answer = refuse("remote.code_wrong", "that code is wrong");
  press("Set password");
  await screen.findByText("that code is wrong");
  expect(sent[0]).toEqual({ url: "/api/password", body: { password: NEW, code: "123456" } });
  expect((screen.getByLabelText(/^Code from/) as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("New password") as HTMLInputElement).value).toBe(NEW);
  type(/^Code from/, "654321");
  answer = () => { body = { ...ON, signed_in: 1, others: 0 }; return reply({ done: "set", ended: 0 }); };
  press("Set password");
  await screen.findByText("Password is on.");
  expect(toastStore.get().map((said) => said.head)).toEqual(["Password set."]);
  expect((screen.getByRole("button", { name: "Sign out everywhere" }) as HTMLButtonElement).disabled).toBe(true);
});

test("changing sends the current password, and too many wrong tries wait", async () => {
  open(ON);
  fireEvent.click(await screen.findByRole("button", { name: "Change the password" }));
  type("Current password", "nope"); type("New password", NEW); type("New password, again", NEW);
  answer = refuse("dashboard.password_wait", "Too many wrong tries. Try again in 30 s.", 30);
  const form = screen.getByRole("form", { name: "Change the password" });
  fireEvent.submit(form);
  await screen.findByText(/Too many wrong tries/);
  expect(sent[0].body).toEqual({ password: NEW, current: "nope" });
  expect((within(form).getByRole("button", { name: "Change password" }) as HTMLButtonElement).disabled).toBe(true);
  expect(within(form).getByText("30 s")).toBeTruthy();
});

test("removing says what it opens and takes a code instead", async () => {
  open(ON);
  fireEvent.click(await screen.findByRole("button", { name: "Remove the password" }));
  expect(screen.getByText(/any device on your network \(192\.168\.1\.0\/24\)/)).toBeTruthy();
  fireEvent.click(screen.getByRole("radio", { name: "A code from your app" }));
  type(/^Code from/, "123456");
  press("Remove password");
  await waitFor(() => expect(sent).toEqual([{ url: "/api/password/remove", body: { code: "123456" } }]));
});

test("signing out everywhere asks once and needs no proof", async () => {
  open(ON);
  fireEvent.click(await screen.findByRole("button", { name: "Sign out everywhere" }));
  answer = () => reply({ done: "signed_out", ended: 2 });
  press("Sign out 2 other browsers");
  await waitFor(() => expect(toastStore.get().map((said) => said.head)).toEqual(["Signed out 2 other browsers."]));
  expect(sent.map((one) => one.url)).toEqual(["/api/password/sign-out"]);
});

test("with no 2FA the page names the command; on the tunnel alone nothing is needed", async () => {
  open({ ...PASSWORD_BODY, code: false });
  expect(await screen.findByText("The first password takes 2FA, which is off")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Set a password" })).toBeNull();
  press("Set up 2FA");
  expect(settingsStore.get().at?.cat).toBe("twofactor");
  openSettings({ cat: "password" });
  passwordStore.set({ body: { lan: false, set: false, editable: false }, problem: null });
  expect(await screen.findByText("Not needed here.")).toBeTruthy();
});

test("an agent's ask opens the form, with who asked and why", async () => {
  const ask = { who: "Claude Code on alice-laptop", reason: "open to the office", asked_at: Date.now() / 1000 - 120 };
  body = PASSWORD_BODY;
  tokenStore.set("token");
  page([node("build-1")]);
  machinesStore.set({ machines: [node("build-1")], total: 1, online: 1, free_slots: 2, password_ask: ask });
  const [notice] = passwordNotices(ask);
  render(<>{notice.content}</>);
  press("Set a password");
  const form = await screen.findByRole("form", { name: "Set a password" });
  expect(within(form).getByText("Asked by Claude Code on alice-laptop")).toBeTruthy();
  fireEvent.click(screen.getAllByRole("button", { name: "Not now", hidden: true })[0]);
  await waitFor(() => expect(sent.map((one) => one.url)).toEqual(["/api/password/not-now"]));
});

test("the words of the list and of a wrong pair", () => {
  expect(passwordWords(null)).toBe("Reading");
  expect(passwordWords({ ...ON, signed_in: 1 })).toBe("On, 1 browser signed in");
  expect(passwordWords(PASSWORD_BODY)).toBe("None, open to your network");
  expect(wrongNew(NEW, NEW)).toEqual({});
});
