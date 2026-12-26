# Data the node keeps fresh

For what a scan or a test needs from the internet and what changes by itself: a scanner's list of
vulnerabilities, virus signatures, a model, a data set. The node fetches it between jobs, in no slot, and
every job and GitHub run reads the copy on the node. Packages of a lockfile belong in a package cache instead.

## Name it in `.mulebox.yml`

    data:
      trivy:
        fetch: trivy image --download-db-only --timeout 1h --cache-dir "$MULEBOX_DATA_DIR"
        every: 6h        # fetched again once this old
        max_age: 3d      # never handed out older; 4 times `every` without it

- `fetch` is one bash command. It writes into `$MULEBOX_DATA_DIR`, an empty folder, which is also where it
  starts. It fetches everything each time: the folder has nothing of the last copy.
- It runs with no checkout, no toolchain of the project and no secret of a CI run, so it names no file of the
  project. Its tools must be on the node, or come in an image (below).
- Give the tool's own time limit room for a slow line: Trivy stops after 5 minutes without `--timeout`.
  mulebox stops a fetch after 2 hours, one inside a run after 30 minutes.
- It must fail when the download fails. mulebox then keeps the copy it has and tries again later.
- `every` is an hour at least; each copy stays 4 hours after a newer one came, for the runs still reading it.
- Pick `max_age` with the user: older than that, a scan is refused instead of passing on old data.
- Files made by a container's root are fine.

With the tool in an image, pinned as the project pins it:

    fetch: docker run --rm -v "$MULEBOX_DATA_DIR:/data" aquasec/trivy:0.58.1 image --download-db-only --timeout 1h --cache-dir /data

## Read it

In a script of a job, or a step of a GitHub run on the node's runner, inside the checkout:

    dir="$(mulebox data path trivy)"
    trivy image --cache-dir "$dir" --skip-db-update --skip-java-db-update example-app:ci

- Keep it on a line of its own as above, with `set -e`: then a failure stops the script.
- The copy is shared: only read it. A tool that writes there gets a copy of its own first
  (`cp -r "$dir/." "$RUNNER_TEMP/trivy"`).
- The first run finds no copy and fetches it there; so does one whose copy is over `max_age`. After that the
  node does it. Take out the step that downloaded it before.
- It works on the node itself: in jobs that are not isolated, and on GitHub runners that are not. An isolated
  one and GitHub's own runners get exit 1 with `data.not_here`: let the script download there, as before.

## See and change it

On the node: `mulebox data list` has every project's with its age and last failure, and `mulebox data fetch
--project <project> <key>` fetches one now. A changed `fetch` is a new entry with no copy yet. What no run asked for in two weeks is
removed, and so is all of it with the project: retiring it or `mulebox project reset --caches --yes`.
