// The 2FA category of Settings (M35.3; docs/design-system/m35/two-factor.html, option A, the
// owner's pick): while it is off, its two ways side by side, each with its command; a one-time key
// typed here opens the QR code; on, since when and what a code is asked for. Nothing here turns
// 2FA off: an open dashboard is open to anyone on the network.

import { Globe, Laptop, LockKeyhole, QrCode as QrIcon, Shield, ShieldCheck, Smartphone, Terminal, Timer, TriangleAlert, Zap, type LucideIcon } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { useStore } from "../../lib/store";
import { IN_TERMINAL, KEY_SIGNS, ON_PAGE, keyProblem, keyTyped, minutesLeft, secretGroups, sinceWords, type Shown, type TwoFactorBody } from "../../lib/twoFactor";
import { openPassword } from "../../state/password";
import { cameStore, loadTwoFactor, showSecret, turnOn, useTwoFactor } from "../../state/twoFactor";
import { Button } from "../../ui/Button";
import { CopyButton } from "../../ui/Copy";
import { cx } from "../../ui/cx";
import { codeReady } from "../remote/CodeField";
import { CodeInput, Note, Under } from "../password/Fields";
import { QrCode } from "./QrCode";

const Command = ({ text, label = "On your dev machine, run" }: { text: string; label?: string }) => (
  <div className="pw-field tf-wide"><span className="text-sm font-medium">{label}</span>
    <span className="pw-command"><code>{text}</code><CopyButton text={text} label="Copy" /></span></div>
);
const State = ({ on, head, children, action }: { on?: boolean; head: string; children: ReactNode; action?: ReactNode }) => {
  const Icon = on ? ShieldCheck : Shield;
  return <div className="pw-state"><Icon aria-hidden className={cx("size-icon", on ? "text-passed" : "text-ink-2")} /><p><b className="font-semibold">{head}</b> <span className="text-ink-2">{children}</span></p>{action}</div>;
};
const Fact = ({ children }: { children: ReactNode }) => <p className="text-sm text-ink-2">{children}</p>;
const Way = ({ Icon, title, mark, wide, children }: { Icon: LucideIcon; title: string; mark?: string; wide?: boolean; children: ReactNode }) => (
  <section className={cx("tf-way", wide && "in-use")}>
    <h4 className="flex items-center gap-2 text-base font-semibold"><Icon aria-hidden className="size-icon" />{title}{mark && <span className="ml-auto text-sm font-normal text-ink-2">{mark}</span>}</h4>
    {children}
  </section>
);

function KeyForm({ editable, onShown }: { editable: boolean; onShown: (key: string, shown: Shown) => void }) {
  const id = useId(), [key, setKey] = useState(""), [problem, setProblem] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    if (key.length < KEY_SIGNS) { setProblem("Type the whole key: four groups of four."); return; }
    setBusy(true);
    const said = await showSecret(key);
    setBusy(false);
    if ("qr" in said) onShown(key, said);
    else setProblem(keyProblem(said.error, said.message));
  };
  return (
    <form noValidate aria-label="The one-time key" className="grid gap-3" onSubmit={(event) => void send(event)}>
      <div className="pw-field">
        <label htmlFor={id}>Key the command printed</label>
        <input id={id} className="rl-code tf-key" type="text" autoComplete="off" autoCapitalize="characters" spellCheck={false} placeholder="XXXX-XXXX-XXXX-XXXX"
          value={key} disabled={!editable || busy} aria-invalid={Boolean(problem)} aria-describedby={problem ? `${id}-d` : undefined}
          onChange={(event) => { setKey(keyTyped(event.target.value)); setProblem(null); }} />
        {problem && <div className="text-sm"><Under id={`${id}-d`} error={problem.replaceAll("`", "")} /></div>}
      </div>
      <div className="pw-ends flex"><Button type="submit" tone="primary" disabled={!editable || busy}>{busy ? "Working" : "Show the QR code"}</Button></div>
    </form>
  );
}

const Off = ({ body, onShown }: { body: TwoFactorBody; onShown: (key: string, shown: Shown) => void }) => (
  <div className="tf-ways">
    <Way Icon={Terminal} title="All in the terminal">
      <Command text={IN_TERMINAL} />
      <Fact>It asks the node's sudo password once, so that jobs can never read the secret. Then the terminal shows the QR code and asks the first code. This page turns to On by itself.</Fact>
      <Note icon={<LockKeyhole aria-hidden className="size-icon-s" />}><span className="text-ink-2">The secret stays inside SSH.</span></Note>
    </Way>
    <Way Icon={QrIcon} title="QR code on this page">
      <Command text={ON_PAGE} />
      <Fact>It asks the node's sudo password once, so that jobs can never read the secret. Then it prints a one-time key, good for 15 minutes and one setup.</Fact>
      <KeyForm editable={body.editable} onShown={onShown} />
      {body.plain && <Note icon={<TriangleAlert aria-hidden className="size-icon-s text-warning" />}><span className="text-ink-2">On plain HTTP, as here, a listener on your network could read the secret on its way to this page.</span></Note>}
    </Way>
  </div>
);

function Scan({ setupKey, shown, onLeave }: { setupKey: string; shown: Shown; onLeave: () => void }) {
  const [code, setCode] = useState(""), [problem, setProblem] = useState<string | null>(null), [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => { form.current?.querySelector("input")?.focus(); }, []);
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => { const timer = setInterval(() => setNow(Date.now() / 1000), 10_000); return () => clearInterval(timer); }, []);
  const send = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    if (!codeReady(code)) { setProblem("Type the six digits your app shows."); return; }
    setBusy(true);
    const refused = await turnOn(setupKey, code);
    setBusy(false);
    if (!refused) { onLeave(); return; }
    setCode("");
    setProblem(refused.error === "remote.code_wrong" ? "Wrong code. 2FA is still off. Type the code the app shows now." : keyProblem(refused.error, refused.message).replaceAll("`", ""));
  };
  return (
    <div className="tf-ways">
      <Way Icon={QrIcon} title="QR code on this page" mark="Key accepted" wide>
        <form ref={form} noValidate aria-label="Scan and type the first code" className="grid gap-3" onSubmit={(event) => void send(event)}>
          <div className="tf-scan">
            <QrCode rows={shown.qr} />
            <div className="tf-side">
              <p><b className="font-semibold">Scan this with the authenticator app on your phone.</b> <span className="text-ink-2">It adds an entry named "mulebox: {shown.label}".</span></p>
              <div className="pw-field tf-wide"><span className="text-sm font-medium">Cannot scan? Type this secret into the app</span>
                <span className="pw-command"><code>{secretGroups(shown.secret)}</code><CopyButton text={shown.secret} label="Copy" /></span></div>
              <CodeInput value={code} onChange={(next) => { setCode(next); setProblem(null); }} error={problem} disabled={busy}
                hint="The first one proves the app has the secret. Then 2FA is on." />
              <div className="pw-ends flex flex-wrap gap-2">
                <Button type="submit" tone="primary" disabled={busy}>{busy ? "Working" : "Turn on 2FA"}</Button>
                <Button tone="ghost" disabled={busy} onClick={onLeave}>Cancel</Button>
              </div>
            </div>
          </div>
          <Note icon={<Timer aria-hidden className="size-icon-s" />}><span className="text-ink-2">The key is good for {minutesLeft(shown.until, now)} more min. Leave this page, and typing the key again shows the same QR code.</span></Note>
        </form>
      </Way>
    </div>
  );
}

const USES: [LucideIcon, string, string][] = [
  [LockKeyhole, "Setting the first dashboard password", "Changing or removing it takes the password or a code."],
  [Laptop, "Pairing a dev machine", "For work away from home, through a relay."],
  [Globe, "Turning away mode on", "And raising limits on the Remote access page."],
  [Zap, "A third boost in a row for one project", "And a change of the order rules sent from a dev machine."],
];

function On({ body }: { body: TwoFactorBody }) {
  const came = useStore(cameStore);
  return (
    <>
      <State on head="2FA is on." action={came ? <Button tone="primary" onClick={() => openPassword()}><LockKeyhole aria-hidden className="size-icon-s" />Back to Password</Button> : null}>
        {sinceWords(body.since)} The "mulebox" entry in your authenticator app gives the codes.
      </State>
      <div className="grid gap-1">
        <h4 className="text-sm font-semibold">A code is asked for</h4>
        <ul className="pw-acts">{USES.map(([Icon, name, more]) => (
          <li key={name}><div className="flex items-start gap-3"><Icon aria-hidden className="mt-hair size-icon-s flex-none text-ink-2" />
            <p><b className="font-semibold">{name}</b><br /><span className="text-sm text-ink-2">{more}</span></p></div></li>
        ))}</ul>
        <Fact>Never for signing in.</Fact>
      </div>
      <Note icon={<Smartphone aria-hidden className="size-icon-s" />}>
        <b className="font-semibold">New or lost phone?</b> <span className="text-ink-2">One command on the node forgets the old secret (docs/install.md, Two-factor codes); then this page offers both ways again. There is no off button here, as anyone on your network can open this dashboard.</span>
      </Note>
    </>
  );
}

export function TwoFactorPane() {
  const { body, problem } = useTwoFactor(), [step, setStep] = useState<{ key: string; shown: Shown } | null>(null);
  const state = body?.state;
  useEffect(() => { if (state === "on") setStep(null); }, [state]);  // set up: the secret is dropped here
  if (!body) return problem ? <p role="alert" className="font-medium">{problem}</p> : <p role="status" className="text-ink-2">Reading</p>;
  if (body.state === "on") return <On body={body} />;
  if (body.state === "cannot") {
    return (
      <>
        <State head="Not on this node.">The queue's node does not run Linux, and only there can mulebox keep the secret where jobs cannot read it.</State>
        <Note icon={<LockKeyhole aria-hidden className="size-icon-s" />}><span className="text-ink-2">The dashboard's password can still be set on the node: <code>mulebox dashboard password</code>.</span></Note>
      </>
    );
  }
  if (body.state === "unknown") return <State head="Not known.">The node's gateway did not answer: {body.why ?? "no reason given"}. <code>mulebox 2fa status</code> on your dev machine asks it again.</State>;
  const live = step && body.key_until === step.shown.until;  // else its key ran out, was replaced or was reset
  return (
    <>
      <State head="2FA is off.">The first dashboard password, pairing a dev machine and away mode wait until it is on.</State>
      {step && !live && <div role="alert"><Note tone="box" icon={<Timer aria-hidden className="size-icon-s" />}><b className="font-semibold">That key is over.</b> 2FA is still off. If your app has the new entry, delete it, then start again.</Note></div>}
      {step && live ? <Scan setupKey={step.key} shown={step.shown} onLeave={() => { setStep(null); void loadTwoFactor(); }} />
        : <Off body={body} onShown={(key, shown) => setStep({ key, shown })} />}
    </>
  );
}
