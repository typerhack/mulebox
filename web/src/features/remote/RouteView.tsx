// The route on the Remote access page (M27.10, page B): the devices away, the relay and the node
// at home as three stations, joined by the two links the bytes take, each with its state in
// words. The node cannot look at the VPS behind the relay, so that is said with the command that
// can. Under 1101px the stations stack and the links run down between them.

import { Check, CircleDashed, Cloud, House, Laptop, LoaderCircle, Minus, Unplug, type LucideIcon } from "lucide-react";

import { deviceLink, devicesSay, hostOf, relayLink, type LinkLook, type LinkWords, type RemoteBody } from "../../lib/remote";
import { cx } from "../../ui/cx";
import { AwayBlock } from "./AwayBlock";
import { Command } from "./Command";

const KNOT: Record<LinkLook, LucideIcon> = { on: Check, down: Unplug, idle: Minus, trying: LoaderCircle };

function Link({ words, name }: { words: LinkWords; name: string }) {
  const Icon = words.word === "Status unknown" ? CircleDashed : KNOT[words.look];
  return (
    <div className="rr-link" data-look={words.look} role="group" aria-label={`${name}: ${words.word}${words.more ? `, ${words.more}` : ""}`}>
      <i aria-hidden />
      <span className="rr-knot"><Icon aria-hidden className={cx("status-icon size-icon-s", words.look === "trying" && "animate-spin motion-reduce:animate-none")} /></span>
      <b>{words.word}</b>
      {words.more && <span>{words.more}</span>}
    </div>
  );
}

export function RouteView({ body, node, now, can }: { body: RemoteBody; node: string; now: number; can: boolean }) {
  const host = hostOf(body.relay);
  return (
    <div className="rr">
      <section className="rr-station" aria-label="Devices away">
        <h3><Laptop aria-hidden className="size-icon" />Devices away</h3>
        <p className="text-sm text-ink-2">{devicesSay(body)}</p>
        <p className="text-sm text-ink-2">A device speaks only mulebox's job messages. No shell, no home network.</p>
      </section>
      <Link words={deviceLink(body, now)} name="Devices to the relay" />
      <section className="rr-station" aria-label="Relay">
        <h3><Cloud aria-hidden className="size-icon" />Relay{host && <small className="font-mono">{host}</small>}</h3>
        <p className="text-sm text-ink-2">
          {host ? "Passes sealed bytes between the two sides. It can read none of them." : "No relay is set for this node yet."}
        </p>
        <p className="flex items-start gap-2 text-sm text-ink-2">
          <CircleDashed aria-hidden className="mt-hair size-icon-s flex-none" />
          <span><b className="font-semibold text-ink-1">VPS not checked.</b> The node cannot look at the VPS itself. From a dev machine:</span>
        </p>
        <Command text={`mulebox relay check ${host ?? "m.example.com"} --vps <your-vps>`} />
      </section>
      <Link words={relayLink(body, now)} name="The relay to the node" />
      <section className="rr-station" aria-label={`${node} at home`}>
        <h3><House aria-hidden className="size-icon" />{node}<small>at home, the gateway</small></h3>
        <AwayBlock body={body} now={now} can={can} />
      </section>
    </div>
  );
}
