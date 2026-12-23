# Development

Requires Python 3.12 or newer, and Node.js 22 with npm for the dashboard's front end (`web/`,
[web/README.md](../web/README.md)): from a checkout, `mulebox setup` builds it and stops without npm,
and the dashboard shows no page until it is built.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/mulebox --version
.venv/bin/python -m pytest              # includes the file-size check
.venv/bin/python -m pytest -n auto      # same, in parallel (about 5x faster)
.venv/bin/python tools/check_line_counts.py
(cd web && npm ci && npm run build)    # the dashboard's page, into mulebox/dashboard/app/
.venv/bin/python tools/screenshots.py   # documentation screenshots, from the dashboard's stand-in data
```

After a VERSION bump, rerun the `pip install -e` step: the installed metadata keeps the old
version until then and the version test fails.

CI and the release process: [docs/releasing.md](releasing.md). Rules for contributors and
agents: [AGENTS.md](../AGENTS.md). Every change bumps [VERSION](../VERSION) and adds an entry to
[PROJECT_LOG.md](../PROJECT_LOG.md).

## Documentation site

The homepage lives in `site/home.js`. The wiki starts at `overview.html` and builds from Markdown in `docs/`. Add pages to the navigation in `site/layout.js`.
From the repository root with Node.js 22 and npm, run

```sh
npm ci --prefix site --ignore-scripts
npm run build --prefix site
python3 -m http.server 8000 --directory site/dist
```

The README's banner, `docs/images/hero-light.svg` and `hero-dark.svg`, is the site's own artwork:
after a change to that or to the design tokens, run `npm run hero --prefix site`.

Open [the local preview](http://localhost:8000/). Rebuild after edits. The build checks local
links and section IDs. It uses relative URLs so the same output works under a project path.

For free hosting, use a public repository. In **Settings → Pages → Build and deployment**,
select **GitHub Actions** as the source. Run **Documentation** on `main` in the Actions tab
for the first deployment. Subsequent changes to the guides or site on `main` publish automatically.
The deployment job reports the site URL. Update the README link if publishing from a fork.
See [GitHub's Pages workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
