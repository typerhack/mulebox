# Compose, package caches and Docker images

## Compose

- mulebox starts the compose files' containers before `setup` and removes them, with their networks
  and volumes, after every job. Never run `docker compose up` or `down` yourself.
- In `setup` and jobs: `docker compose exec -T <service> ...`, with no `-f` or `-p`.
- Published ports move: read `MULEBOX_PORT_<SERVICE>_<PORT>`, on 127.0.0.1.
- `install:` runs in the project's image with `docker compose exec`.
- The node's `job_env` reaches services, and the service's own value wins.
- Services get 65536 open files unless they set `ulimits.nofile`.

## Package caches

- `needs: [cache-pnpm, cache-composer, cache-npm, cache-pip]` turns them on. Commands on the
  machine use them by themselves.
- A container sees a cache only if the compose file mounts `${MULEBOX_CACHE_PNPM}`,
  `${MULEBOX_CACHE_COMPOSER}`, `${MULEBOX_CACHE_NPM}` or `${MULEBOX_CACHE_PIP}`.
- To replace an external cache volume, mount the cache on the same container path in a CI-only
  compose file. External volumes stay refused.
- Mount the pnpm store at the same path as on the machine, or pnpm may recreate `node_modules` and
  install again.
- A service with a cache runs as root or `${UID}:${GID}`.
- Every branch of a project on a machine shares its cache. Clearing it is a person's job on the
  node: ask, and do not ssh in.

## Where images come from

- `mulebox mirrors`: the sources the node's jobs pull from, in order (`docker.io` is Docker Hub). A
  job's log says which source served each image.
- A pull from Docker Hub fails or crawls: propose a mirror for this project, `mulebox mirrors add
  <mirror> --project` (its list goes first; without `--project`, every node's).
- Change mirrors when the user asks or agreed, and tell them what you changed.
- Mirrors are kept on the node, never in `.mulebox.yml`.
