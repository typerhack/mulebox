// The 2FA category: both ways while off, the key and its refusals, the QR code and first code, on
// with the way back to Password, and a node that cannot.

import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { tokenStore } from "../../lib/api";
import { reply } from "../../lib/heldServer.testing";
import { TWO_FACTOR_BODY, otherReads } from "../../lib/otherReads.testing";
import { keyTyped, twoFactorWords, type TwoFactorBody } from "../../lib/twoFactor";
import { toastStore } from "../../state/notices";
import { EMPTY_SETTINGS, openSettings, settingsStore } from "../../state/settings";
import { cameStore, setUpFromPassword, twoFactorStore } from "../../state/twoFactor";
import { node, page } from "../settings/testing";

const OFF: TwoFactorBody = { state: "off", editable: true, plain: true };
const KEY = "ABCD-EFGH-JKLM-NPQR";
let sent: { url: string; body: Record<string, string> }[] = [], body: TwoFactorBody, answer: () => Promise<Response>;

beforeEach(() => {
  sent = [];
  vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
    if (init?.method === "POST") { sent.push({ url, body: JSON.parse(String(init.body)) }); return answer(); }
    return url === "/api/two-factor" ? reply(body) : otherReads(url) ?? reply("no", 404);
  }));
});
afterEach(() => {
  cleanup();
  settingsStore.set(EMPTY_SETTINGS); toastStore.set([]); tokenStore.set(undefined); cameStore.set(false);
  twoFactorStore.set({ body: null, problem: null }); vi.unstubAllGlobals();
});

function open(at: TwoFactorBody) {
  body = at;
  page([node("build-1")]);
  openSettings({ cat: "twofactor" });
}
const refuse = (error: string, message: string) => () => reply(JSON.stringify({ error, message }), 409);
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

test("the key opens the QR code, and the app's first code turns 2FA on", async () => {
  open(OFF);
  const field = await screen.findByLabelText("Key the command printed") as HTMLInputElement;
  expect(screen.getByText("mulebox 2fa setup")).toBeTruthy();
  expect(screen.getByText("mulebox 2fa setup --on-page")).toBeTruthy();
  fireEvent.change(field, { target: { value: "abcd efgh" } });
  press("Show the QR code");
  expect(screen.getByText(/Type the whole key/)).toBeTruthy();
  expect(sent).toEqual([]);
  fireEvent.change(field, { target: { value: "abcd efgh jklm npqr" } });
  answer = refuse("remote.setup_key_wrong", "that is not the one-time key; 4 more tries");
  press("Show the QR code");
  await screen.findByText("Wrong key: 4 tries left. Nothing was shown.");
  const until = Date.now() / 1000 + 600;
  answer = () => { body = { ...OFF, state: "key", key_until: until }; return reply({ secret: "ABCDEFGH", qr: ["101", "010", "101"], label: "build-1", until }); };
  press("Show the QR code");
  await screen.findByRole("img", { name: "QR code for the authenticator app" });
  expect(screen.getByText("ABCD EFGH")).toBeTruthy();
  expect(sent.at(-1)).toEqual({ url: "/api/two-factor/begin", body: { key: KEY } });
  answer = refuse("remote.code_wrong", "no");
  fireEvent.change(screen.getByLabelText(/^Code from/), { target: { value: "000000" } });
  press("Turn on 2FA");
  await screen.findByText(/Wrong code. 2FA is still off/);
  twoFactorStore.set({ body: { ...body, key_until: until + 60 }, problem: null });  // another key took its place
  await screen.findByText("That key is over.");
  expect(screen.queryByText("ABCD EFGH")).toBeNull();
  twoFactorStore.set({ body, problem: null });
  await screen.findByText("ABCD EFGH");
  answer = () => { body = TWO_FACTOR_BODY; return reply({ two_factor: "set" }); };
  fireEvent.change(screen.getByLabelText(/^Code from/), { target: { value: "123456" } });
  press("Turn on 2FA");
  await screen.findByText("2FA is on.");
  expect(sent.at(-1)).toEqual({ url: "/api/two-factor/finish", body: { key: KEY, code: "123456" } });
  expect(screen.queryByText("ABCD EFGH")).toBeNull();
  twoFactorStore.set({ body: { ...OFF, state: "key", key_until: until }, problem: null });
  await screen.findByText("2FA is off.");
  expect(screen.queryByText("ABCD EFGH")).toBeNull();
});

test("on offers no way off, and goes back to Password for who came from there", async () => {
  open(TWO_FACTOR_BODY);
  await screen.findByText("2FA is on.");
  expect(screen.queryByRole("button", { name: "Back to Password" })).toBeNull();
  setUpFromPassword();
  fireEvent.click(await screen.findByRole("button", { name: "Back to Password" }));
  await waitFor(() => expect(settingsStore.get().at?.cat).toBe("password"));
  expect(cameStore.get()).toBe(false);
});

test("a node that cannot, HTTPS, and the words", async () => {
  open({ ...OFF, state: "cannot" });
  await screen.findByText("Not on this node.");
  twoFactorStore.set({ body: { ...OFF, state: "unknown", why: "sudo asked for a password" }, problem: null });
  await screen.findByText(/sudo asked for a password/);
  twoFactorStore.set({ body: { ...OFF, plain: false }, problem: null });
  await screen.findByText("2FA is off.");
  expect(screen.queryByText(/plain HTTP/)).toBeNull();
  expect(keyTyped("abcdefghjklmnpqrST")).toBe(KEY);
  expect([null, OFF, { ...OFF, state: "key" as const }, { ...OFF, state: "cannot" as const }].map(twoFactorWords)).toEqual(["Reading", "Off", "Waiting for its key", "Not on this node"]);
});
