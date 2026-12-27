# Downloads: before a job starts, and once instead of every run

A slot is for work. A job downloads while it waits in line, two jobs at a time, and takes a slot when it
is ready. mulebox fetches the images of the compose files and of their builds by itself. It cannot see a
download inside a job's own command, so the project names it. Tell the user what you changed.

## Name the download step

    download: bash scripts/fetch-browsers.sh     # top level, or on one job; `false` on a job: not this step

- One command that only downloads, into a folder that lasts: a package cache (`needs: [cache-pnpm]` and
  the like). What it writes in the checkout is lost.
- It runs with one core, with the job's files and environment, and with no compose services.
- It must be safe to run twice, and quick when everything is there already.
- The job's own command then uses what is there. If the step fails, it runs again in the job's slot.
- `false` leaves out only this step: the job's images are still downloaded in line.
- No build, no tests and no install scripts in it: those are work, and belong in a slot.

A GitHub run cannot download ahead: GitHub gives its steps only when it starts. Use the next part there.

# The same download in every run

A job's log says `mulebox: apt took 51 min to download ...`, or its card shows the same download each
time. What a job installs with apt inside its container is thrown away with the container. Take the
first that fits.

## 1. Put the packages in an image (best for a compose service)

Give the service a `build:` in place of `image:`, with a small Dockerfile:

    FROM node:22
    RUN apt-get update && apt-get install -y --no-install-recommends libnss3 libgbm1

The node keeps the built layer, so later jobs download nothing until that line changes.

## 2. Keep them between builds (a Dockerfile rebuilt on purpose, for security updates)

    RUN --mount=type=cache,target=/var/cache/apt/archives,sharing=locked \
        --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
        rm -f /etc/apt/apt.conf.d/docker-clean \
        && echo 'APT::Keep-Downloaded-Packages "true";' > /etc/apt/apt.conf.d/99keep \
        && apt-get update && apt-get upgrade -y && apt-get install -y ffmpeg

Only what is new is downloaded again, also after a build that was cut off. Take out a `rm -rf
/var/lib/apt/lists/*` in that step, which would empty the second one. `sharing=locked` makes a second build wait
rather than fail on apt's lock. Neither ends up in the image.

## 3. Keep them in the project's package cache (a script in a running container)

With `needs: [cache-pnpm]` (or another cache) mounted, copy `/var/cache/apt/archives/*.deb` to a folder
of its own beside the cache and `dpkg -i` them next time. Remove
`/etc/apt/apt.conf.d/docker-clean` first, or apt deletes what it downloaded. Write under a temporary
name and move it once whole, as two jobs may run at once.

## Fewer packages

`playwright install-deps` also brings a virtual screen, graphics drivers and fonts. A headless browser
needs about 20 libraries: name them, with `--no-install-recommends`.
