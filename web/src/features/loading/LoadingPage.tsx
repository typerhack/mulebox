// What the page shows until its script has come (M33.19): the page's own boxes, empty, and a line
// that says so. Made into index.html when the front end is built (dev/loadingPage.tsx), so it is
// there with the stylesheet, long before the script on a slow line. React then draws the page in
// its place, box over box. Nothing here runs: no hook, no handler.

import { Cpu, HardDrive, MemoryStick, Server } from "lucide-react";

import { Empty, Panel } from "../../ui/Panel";

const HINT = "If this stays, load the page again. A browser extension may also be blocking the page's scripts; `mulebox queue` shows the same in a terminal.";

// `marks`: every logo's drawing; theme.js names the one to show (styles/logo-mark.css).
export function LoadingPage({ marks }: { marks: string }) {
  return (
    <div className="loading-page">
      <header className="border-b border-line bg-surface-0">
        <div className="flex min-h-head items-center gap-2 px-gutter">
          <span className="brand inline-flex items-center gap-2 text-lg font-semibold tracking-tight">
            <span className="contents" dangerouslySetInnerHTML={{ __html: marks }} />mulebox
          </span>
          <span role="status" className="ml-auto text-sm font-medium text-ink-2">Loading</span>
        </div>
      </header>
      <main className="grid gap-gap px-gutter pt-gap pb-7">
        <div className="top-row">
          <Panel title="CPU" label="CPU" icon={<Cpu aria-hidden className="size-icon" />}><div className="min-h-graph" /></Panel>
          <div className="top-side">
            <Panel title="Memory" label="Memory" icon={<MemoryStick aria-hidden className="size-icon" />}>{null}</Panel>
            <Panel title="Disk" label="Disk" icon={<HardDrive aria-hidden className="size-icon" />}>{null}</Panel>
          </div>
          <Panel title="Machines" label="Machines" icon={<Server aria-hidden className="size-icon" />}>{null}</Panel>
        </div>
        <Panel title="Jobs" label="Jobs" strong><Empty title="Loading the dashboard" hint={HINT} /></Panel>
      </main>
    </div>
  );
}
