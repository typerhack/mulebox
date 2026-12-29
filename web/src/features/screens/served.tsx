// The screens the servers answer with by themselves, where the app cannot run: an address that is not
// there, a page that failed, too many tries at the sign-in, a dev machine's page with no session. Made at
// build time into app/screens/<name>.html (dev/screenPages.tsx) and sent by mulebox/dashboard/screens.py,
// which knows their names and statuses. Some are seen before a sign-in, so none says more than that this
// is mulebox. `{{at}}`, `{{wait}}` and `{{s}}` are the server's to fill in.

import type { ReactNode } from "react";

import { Screen } from "./Screen";

export interface Served { title: string; again?: string; screen: ReactNode }

const Home = () => <a className="screen-link" href="/">Open the dashboard</a>;
const Type = ({ children }: { children: string }) => <code className="screen-command">{children}</code>;

export const SERVED: Record<string, Served> = {
  missing: {
    title: "Nothing at this address",
    screen: <Screen whole scene="missing" code={404} title="Nothing at this address" say={["Check the address, or go to the dashboard."]}><Home /></Screen>,
  },
  broken: {
    title: "Something went wrong",
    screen: (
      <Screen whole scene="broken" code={500} title="Something went wrong"
        say={["The dashboard could not make this page. Jobs go on without it.", "Try again. If it stays, start the dashboard again on the machine that serves it:"]}>
        <Type>mulebox service restart dashboard</Type><Home />
      </Screen>
    ),
  },
  "broken-away": {
    title: "Something went wrong",
    screen: (
      <Screen whole scene="broken" code={500} title="Something went wrong"
        say={["This machine could not make the page. Jobs go on without it.", "Open the dashboard again from the mulebox icon, or with:"]}>
        <Type>mulebox dashboard open</Type>
      </Screen>
    ),
  },
  updating: {
    title: "Updating", again: "30",
    screen: (
      <Screen whole scene="updating" code={503} title="Updating"
        say={["An update is being installed. This usually takes a minute or two.", "This page tries again by itself."]} />
    ),
  },
  off: {
    title: "mulebox is turned off", again: "30",
    screen: (
      <Screen whole scene="off" code={503} title="mulebox is turned off"
        say={["Its owner turned it off on this machine. There, this turns it on again:"]}><Type>mulebox on</Type></Screen>
    ),
  },
  tries: {
    title: "Too many tries", again: "{{s}};url=/login",
    screen: (
      <Screen whole scene="tries" code={429} title="Too many tries"
        say={["Too many wrong passwords came from this device. Try again in {{wait}}, at {{at}}. The sign-in then comes back by itself.",
              "Forgot the password? It cannot be read or sent from here. On the machine that runs mulebox, this sets a new one:"]}>
        <Type>mulebox dashboard password</Type>
      </Screen>
    ),
  },
  closed: {
    title: "This page has closed",
    screen: (
      <Screen whole scene="unavailable" title="This page has closed"
        say={["Its address works once, and it closes by itself when no page has been open for a while.", "Open the dashboard again from the mulebox icon, or with:"]}>
        <Type>mulebox dashboard open</Type>
      </Screen>
    ),
  },
};
