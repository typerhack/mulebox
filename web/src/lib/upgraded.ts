// A page left open across an upgrade runs the old code until reloaded: the dashboard restarts
// with every upgrade, so its event stream drops and opens again. On each reopening the page asks
// `/healthz` for the version; when it differs from the one the page loaded with, it reloads,
// keeping its address. Not under an open window (a node's settings, a review), where a reload
// would lose what the viewer is doing: then once no window is open, checked every 2 s.
// A build that changed under the same version (a node set up again from another checkout) is
// told by the page's own script: on a reopening the page reads `/` and compares the module it
// names with the one it runs (M32.5).

const WAIT_MS = 2000;

export const isNewer = (loaded: string | undefined, now: string | undefined) =>
  Boolean(loaded && now && loaded !== now);

export const busy = (doc: Document = document) => doc.querySelector('[role="dialog"]') !== null;

export function reloadWhenFree(reload: () => void = () => window.location.reload(),
                               isBusy: () => boolean = busy): () => void {
  if (!isBusy()) {
    reload();
    return () => undefined;
  }
  const timer = setInterval(() => {
    if (isBusy()) return;
    clearInterval(timer);
    reload();
  }, WAIT_MS);
  return () => clearInterval(timer);
}

// The module script a page names (Vite puts one in the built index.html), as a path.
export function moduleScript(html: string): string | null {
  const tag = /<script\b[^>]*\btype=["']module["'][^>]*>/i.exec(html)?.[0];
  const src = tag && /\bsrc=["']([^"']+)["']/i.exec(tag)?.[1];
  return src ? new URL(src, "http://page.invalid").pathname : null;
}

export function runningScript(doc: Document = document): string | null {
  const src = doc.querySelector<HTMLScriptElement>('script[type="module"][src]')?.getAttribute("src");
  return src ? new URL(src, "http://page.invalid").pathname : null;
}

// True only when both are known and differ: a page that cannot read `/` stays as it is.
export const otherBuild = (html: string | null, doc: Document = document) => {
  const served = html ? moduleScript(html) : null, mine = runningScript(doc);
  return Boolean(served && mine && served !== mine);
};
