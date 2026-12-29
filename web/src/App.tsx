// The page: the header with its marks, the one line kept in sight for what stops work, the top
// row that every page keeps, and under it the view the hash names. Every other notice is in the
// panel the header's mark opens (features/notices/); what just happened is a toast.
// Where there is nothing to show, a screen stands under the header and says why (features/screens/).

import { useEffect, useState } from "react";

import { away, AWAY_VIEWS, type Away } from "./lib/away";
import { go, useHash, useRoute, type Route } from "./lib/router";
import { startLive } from "./state/live";
import { startSeen } from "./state/seen";
import { startStorage } from "./state/storage";
import { startRetired } from "./state/retired";
import { startAsks } from "./state/asks";
import { openPassword } from "./state/password";
import { followHidden } from "./state/notices";
import { AwayRemotePage } from "./features/away/AwayRemotePage";
import { AskPage } from "./features/permission/AskPage";
import { OnlyAtHome } from "./features/away/OnlyAtHome";
import { AskWindowHost } from "./features/asks/AskWindow";
import { Header } from "./features/header/Header";
import { HistoryPage } from "./features/history/HistoryPage";
import { JobPage } from "./features/job/JobPage";
import { JobsBox } from "./features/jobs/JobsBox";
import { MachinesPage } from "./features/machines/MachinesPage";
import { LowReviewHost } from "./features/notices/LowReview";
import { SettingsHost } from "./features/settings/SettingsWindow";
import { Toasts } from "./features/notices/Toasts";
import { StatsPage } from "./features/stats/StatsPage";
import { StoragePage } from "./features/storage/StoragePage";
import { UsagePage } from "./features/usage/UsagePage";
import { RetiredPage } from "./features/retired/RetiredPage";
import { RemotePage } from "./features/remote/RemotePage";
import { CauseScreen, Guard, Missing, NoSuchJob, useCause } from "./features/screens/InPlace";
import { RetireWindowHost } from "./features/retired/RetireWindow";
import { TopRow } from "./features/top/TopRow";
import { TipProvider } from "./ui/Tip";

const AT_HOME: Record<string, string> = { storage: "Storage", stats: "Statistics", usage: "Usage", retired: "Retired projects" };

// The top row and the page under it; a job nobody knows is a screen of its own (features/screens/).
function Page({ route, at }: { route: Route; at: Away | null }) {
  const [unknown, setUnknown] = useState<string | null>(null);
  const place = route.page === "job" ? `job/${route.jobId}` : route.page;
  useEffect(() => setUnknown(null), [place]);  // asked again each time it is opened
  if (route.page === "job" && unknown === route.jobId) return <NoSuchJob id={route.jobId} />;
  return (
    <main className="grid gap-gap px-gutter pt-gap pb-7">
      <TopRow />
      {at && !AWAY_VIEWS.has(route.page) ? <OnlyAtHome at={at} name={AT_HOME[route.page] ?? "This page"} />
        : route.page === "job" ? <JobPage key={route.jobId} jobId={route.jobId} onUnknown={() => setUnknown(route.jobId)} />
        : route.page === "machines" ? <MachinesPage />
        : route.page === "storage" ? <StoragePage />
          : route.page === "history" ? <HistoryPage />
            : route.page === "stats" ? <StatsPage />
              : route.page === "usage" ? <UsagePage />
                : route.page === "retired" ? <RetiredPage />
                : route.page === "remote" ? (at ? <AwayRemotePage at={at} /> : <RemotePage />)
                : <JobsBox />}
    </main>
  );
}

export function App() {
  const route = useRoute(), cause = useCause(route.page);
  useEffect(() => startLive(), []);
  useEffect(() => startSeen(), []);
  const at = away();  // served by this dev machine, away from home: no storage, retirements or asks there
  useEffect(() => (at ? undefined : startStorage()), []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => (at ? undefined : startRetired()), []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => (at ? undefined : startAsks()), []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => followHidden(), []);
  const hash = useHash();
  useEffect(() => {  // the link an agent gives its user (`mulebox dashboard password --ask`)
    if (hash !== "#/settings/password" || away()) return;
    openPassword();
    go("/");
  }, [hash]);
  if (route.page === "ask") return <TipProvider><AskPage key={route.askId} id={route.askId} /></TipProvider>;
  return (
    <TipProvider>
      <Header page={route.page} />
      <Guard place={hash}>
        {route.page === "missing" ? <Missing /> : cause ? <CauseScreen cause={cause} /> : <Page route={route} at={at} />}
      </Guard>
      <AskWindowHost />
      <SettingsHost />
      <LowReviewHost />
      <RetireWindowHost />
      <Toasts />
    </TipProvider>
  );
}
