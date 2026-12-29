// The page an agent's link opens (`#/ask/<id>`; docs/design-system/m36/permission.html, option A): the one
// question and nothing else, the same at home and on the page a dev machine opens away from home.

import { away } from "../../lib/away";
import { usePermissionAsk, type OneAsk } from "../../state/permission";
import { Button } from "../../ui/Button";
import { Logo } from "../../ui/Logo";
import { Screen } from "../screens/Screen";
import { PermissionForm } from "./PermissionForm";

function Body({ ask, problem, look }: OneAsk) {
  if (ask) return <PermissionForm ask={ask} />;
  if (problem) {
    return (
      <div className="pa">
        <h1 className="pa-q">The question could not be read</h1>
        <p role="alert" className="text-ink-2">{problem}</p>
        <div className="pa-acts"><Button onClick={look}>Try again</Button></div>
      </div>
    );
  }
  return <p role="status" className="text-ink-2">Reading the question</p>;
}

export function AskPage({ id }: { id: string }) {
  const at = away(), one = usePermissionAsk(id);
  // One never asked and another dev machine's are said in the same words: the node does not tell which.
  if (one.gone) {
    return (
      <Screen whole scene="missing" code={404} title="No such question"
        say={[`${at ? at.node : "The node"} has no question \`${id}\`${at ? " that this machine may see from away" : ""}. Nothing was allowed.`,
              "Check the address, or tell your agent to send the job again."]}>
        <a className="screen-link" href="#/">Open the dashboard</a>
      </Screen>
    );
  }
  return (
    <div className="pa-page">
      <header className="flex items-center gap-2 font-semibold">
        <a href="#/" className="brand inline-flex items-center gap-2 text-lg tracking-tight no-underline"><Logo />mulebox</a>{at && <span className="text-sm font-normal text-ink-2">{at.node}</span>}
        <a href="#/" className="ml-auto text-sm font-medium">Open the dashboard</a>
      </header>
      <main className="pa-card"><Body {...one} /></main>
    </div>
  );
}
