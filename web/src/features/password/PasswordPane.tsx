// The Password category of Settings (M35.1; docs/design-system/m35/password.html, option A, the
// owner's pick): whether the dashboard asks for a password, in words; then what can be done, each
// act opening its form in its place with its own button. Nothing here waits for the window's Save.

import { Globe, KeyRound, LockKeyhole, LockKeyholeOpen, LogOut, ShieldCheck, Terminal, TriangleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { PASSWORD_COMMAND, browsers, others, type Act, type PasswordAsk, type PasswordBody } from "../../lib/password";
import { useStore } from "../../lib/store";
import { formStore, usePassword, usePasswordAsk } from "../../state/password";
import { Button } from "../../ui/Button";
import { CopyButton } from "../../ui/Copy";
import { Note } from "./Fields";
import { ChangeForm, RemoveForm, SetForm, SignOutForm } from "./Forms";

const State = ({ icon, head, children, action }: { icon: ReactNode; head: string; children: ReactNode; action?: ReactNode }) => (
  <div className="pw-state">{icon}<p><b className="font-semibold">{head}</b> <span className="text-ink-2">{children}</span></p>{action}</div>
);

const Command = () => <span className="pw-command"><code>{PASSWORD_COMMAND}</code><CopyButton text={PASSWORD_COMMAND} label="Copy the command" /></span>;

const Tunnel = () => (
  <Note icon={<Terminal aria-hidden className="size-icon-s" />}><span className="text-ink-2">The SSH tunnel (127.0.0.1) never asks for a password, set or not.</span></Note>
);
const Http = () => (
  <Note tone="warn" icon={<TriangleAlert aria-hidden className="size-icon-s text-warning" />}>
    <b className="font-semibold">This dashboard is on plain HTTP.</b> Anyone listening on your network can read what a browser sends, the password too. Pick one you use nowhere else. HTTPS is turned on on the node: <code>lan_tls</code> in node.toml.
  </Note>
);

function Unset({ body, open, ask }: { body: PasswordBody; open: boolean; ask?: PasswordAsk }) {
  return (
    <>
      <State icon={<LockKeyholeOpen aria-hidden className="size-icon text-ink-2" />} head="No password."
        action={body.code && body.editable && !open ? <Button tone="primary" onClick={() => formStore.set({ act: "set" })}><LockKeyhole aria-hidden className="size-icon-s" />Set a password</Button> : null}>
        Any device on your network ({body.range}) can open this dashboard, read job logs and steer jobs.
      </State>
      {!body.code ? (
        <div className="pw-form">
          <h4 className="flex items-center gap-2 text-base font-semibold"><ShieldCheck aria-hidden className="size-icon" />Turn on 2FA first, or use the node</h4>
          <p className="max-w-read">The first password takes a code from an authenticator app on your phone, and 2FA is not set up on this node yet. Without that check, anyone on your network could set a password here and lock you out.</p>
          <div className="pw-field"><span className="text-sm font-medium">Without 2FA, on the node, run</span><Command /></div>
          <p className="text-sm text-ink-2">It asks twice and applies at once. 2FA is part of remote access: <code>mulebox remote setup</code> on your dev machine takes you through it, QR code included. Without a relay, its one sudo step alone turns 2FA on (Node configuration, Pairing a dev machine).</p>
        </div>
      ) : open && body.editable ? <SetForm body={body} ask={ask} /> : null}
    </>
  );
}

const ACTS: { act: Act; name: string; go: string; Icon: LucideIcon; tone?: "danger" }[] = [
  { act: "change", name: "Change the password", go: "Change", Icon: KeyRound },
  { act: "out", name: "Sign out everywhere", go: "Sign out", Icon: LogOut },
  { act: "remove", name: "Remove the password", go: "Remove", Icon: LockKeyholeOpen, tone: "danger" },
];

function Set({ body, open, ask }: { body: PasswordBody; open: Act | null; ask?: PasswordAsk }) {
  const out = body.others ?? 0, here = body.here ? "This browser stays signed in." : "This page is on the tunnel, which never asks.";
  const says: Partial<Record<Act, string>> = {
    change: `Takes the current password${body.code ? " or a code" : ""}. Signs out every other browser.`,
    out: out ? `Ends the sign-in of ${others(out)}. ${here}` : "No other browser is signed in.",
    remove: "Opens the dashboard again to every device on your network.",
  };
  return (
    <>
      <State icon={<LockKeyhole aria-hidden className="size-icon text-passed" />} head="Password is on.">
        A sign-in lasts 24 hours. {browsers(body.signed_in ?? 0)} {body.signed_in === 1 ? "is" : "are"} signed in{body.here ? ", this one included" : ""}.
      </State>
      <ul className="pw-acts">
        {ACTS.map(({ act, name, go, Icon, tone }) => (
          <li key={act}>
            <div className="pw-act">
              <p><b className="font-semibold">{name}</b><br /><span className="text-sm text-ink-2">{says[act]}</span></p>
              <Button tone={tone} aria-label={name} aria-expanded={open === act} disabled={!body.editable || (act === "out" && !out)}
                onClick={() => formStore.set(open === act ? null : { act })}><Icon aria-hidden className="size-icon-s" />{go}</Button>
            </div>
            {open === act && body.editable && (act === "change" ? <ChangeForm body={body} ask={ask} /> : act === "out" ? <SignOutForm body={body} /> : <RemoveForm body={body} />)}
          </li>
        ))}
      </ul>
    </>
  );
}

export const PasswordSays = () => {
  const { body } = usePassword();
  return <>One shared password for everyone who opens the dashboard {body?.url ? <>at <code className="wrap-anywhere">{body.url}</code></> : "on your network"}. Optional. {body?.lan !== false && "It has its own button and applies at once, with no restart; Save below does not touch it."}</>;
};

export function PasswordPane() {
  const { body, problem } = usePassword(), form = useStore(formStore), waiting = usePasswordAsk();
  if (!body) return problem ? <p role="alert" className="font-medium">{problem}</p> : <p role="status" className="text-ink-2">Reading</p>;
  if (!body.lan) {
    return (
      <>
        <State icon={<Terminal aria-hidden className="size-icon text-ink-2" />} head="Not needed here.">This dashboard is reached only through the SSH tunnel, which lets in whoever holds your SSH key. A password would guard nothing.</State>
        <Note icon={<Globe aria-hidden className="size-icon-s" />}><span className="text-ink-2">It matters once the dashboard is served to your network (<code>mode = "lan"</code> in node.toml): docs/install.md, Dashboard on the LAN.</span></Note>
      </>
    );
  }
  const act = form?.act === "asked" ? (body.set ? "change" : "set") : form?.act ?? null;
  const ask = form?.ask ?? (act === "set" || act === "change" ? waiting ?? undefined : undefined);
  return (
    <>
      {body.set ? <Set body={body} open={act} ask={ask} /> : <Unset body={body} open={act === "set"} ask={ask} />}
      {!body.tls && <Http />}
      <Tunnel />
    </>
  );
}
