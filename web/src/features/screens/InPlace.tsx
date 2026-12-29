// The screens of the app itself (M36.7), each in the place of a page that has nothing to show: an address
// that is not there, a job nobody knows, a fault of the page's own, and why no queue ever came
// (lib/causes.ts). The header stays above them, as it leads on.

import { Component, type ReactNode } from "react";

import { away } from "../../lib/away";
import { causeOf, type Cause } from "../../lib/causes";
import type { Route } from "../../lib/router";
import { useStore } from "../../lib/store";
import { connStore, healthStore, useQueue } from "../../state/live";
import { CopyButton } from "../../ui/Copy";
import { TipProvider } from "../../ui/Tip";
import { Screen } from "./Screen";

const Command = ({ text }: { text: string }) => (
  <span className="inline-flex max-w-full items-center gap-2"><code className="screen-command">{text}</code><CopyButton text={text} label="Copy the command" /></span>
);

export const Missing = () => (
  <Screen scene="missing" code={404} title="Nothing at this address" say={["Check the address, or go to the queue."]}>
    <a className="screen-link" href="#/">Go to the queue</a>
  </Screen>
);

export function NoSuchJob({ id }: { id: string }) {
  const at = away();
  return (
    <Screen scene="missing" code={404} title="No such job"
      say={[`${at ? at.node : "The node"} has no job \`${id}\`${at ? " that this machine may see from away" : ""}.`, "Check the id, or look for the job in History."]}>
      <a className="screen-link" href="#/history">Open History</a><a className="screen-link" href="#/">Go to the queue</a>
    </Screen>
  );
}

export const CauseScreen = ({ cause }: { cause: Cause }) => (
  <Screen {...cause}>{cause.command && <Command text={cause.command} />}{cause.relay && <a className="screen-link" href="#/remote">{cause.relay}</a>}</Screen>
);

// What stands in the place of the page the hash names, if anything. Another page than the queue may still
// load what it shows while the queue alone fails; with no way to the node at all, none can. A dev machine's
// Remote access page stays, as it says itself what it can do without the node.
export function useCause(page: Route["page"]): Cause | null {
  const cause = causeOf(useStore(connStore), useStore(healthStore), useQueue() !== null, away());
  if (!cause || page === "missing" || (away() && page === "remote")) return null;
  return cause.scene === "broken" && page !== "queue" ? null : cause;
}

// A fault while a page is drawn. `whole`: around everything, the header too.
// `place`: the page it is around; another one is drawn anew.
export class Guard extends Component<{ whole?: boolean; place?: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });

  componentDidUpdate(before: { place?: string }) {
    if (this.state.failed && before.place !== this.props.place) this.setState({ failed: false });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    const { whole } = this.props;
    return (
      <TipProvider>
        <Screen whole={whole} scene="broken" title="Something went wrong"
          say={[`This page stopped on a fault of its own. Jobs go on without it.${whole ? "" : " The other pages above still work."}`,
                "Load it again. If it happens again, ask your agent to report it, or run this:"]}>
          <Command text="mulebox feedback guide" />
          <button type="button" className="screen-link" onClick={() => window.location.reload()}>Load the page again</button>
        </Screen>
      </TipProvider>
    );
  }
}
