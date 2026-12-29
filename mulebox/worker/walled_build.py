"""A compose job sent from away that builds (design.md, Compose from away, stage 3; M27.8): each
`build:` is made in a builder of the job's own, on the job's walled network, never in the node's
engine, whose builds run on the node's network.

`take` turns each service's `build:` into a `Build` and gives the service its tag with
`pull_policy: never`; `prepare` writes each context's tar and the builder's config into the
job's folder; `lines` are the job's script on the node, after the proxy and before `up`: the
builder (BuildKit rootless, pinned by digest) started with its sandbox's options and asked until
it answers, each build fed its tar, its image streamed into a file, checked
(build_archive.py) and loaded, and the builder removed with its state. Its options and why each
is needed: builder_options.py.
"""

from __future__ import annotations

import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mulebox.common import image_sources
from mulebox.worker import build_context, builder_options, walled
from mulebox.worker.walled import refused as _refuse

Model = dict[str, Any]
HOME = "/home/user"
CONTEXTS = f"{HOME}/mulebox-contexts"
WAIT = 120  # asks, half a second apart, before the builder counts as not started
# What a walled build may not have, besides what compose_policy.py refuses for every build.
_REFUSED = {
    "additional_contexts": "names other build contexts",
    "secrets": "is given secrets",
    "cache_from": "takes a cache from elsewhere (cache_from:)",
    "extra_hosts": "maps names to addresses",
    "isolation": "picks its own isolation",
    "dockerfile_inline": "writes its Dockerfile inline",
    "ulimits": "changes its limits",
    "shm_size": "changes its shared memory",
}


@dataclass(frozen=True)
class Build:
    service: str
    tag: str
    context: Path
    dockerfile: str  # relative to the context
    target: str | None = None
    args: Mapping[str, str] = field(default_factory=dict)
    labels: Mapping[str, str] = field(default_factory=dict)


def _platforms(spec: Model) -> None:
    given = spec.get("platforms") or []
    native = builder_options.native_platform()
    if any(str(p) != native for p in given):
        raise _refuse(f"a build for {', '.join(map(str, given))}; a job from away builds "
                      f"for the node's own platform ({native}) only")


def check(name: str, build: Any) -> Model:
    """A service's `build:`, in its long form. ComposeError for what no walled build may have, by
    the compose files alone, so `mulebox doctor` says it too (client/compose_check.py)."""
    build = {"context": build} if isinstance(build, str) else dict(build)
    for key, why in _REFUSED.items():
        if build.get(key):
            raise _refuse(f"service {name} has a build that {why}")
    if build.get("network") not in (None, "", "default"):
        raise _refuse(f"service {name} builds on the network {build['network']}")
    if "://" in str(build.get("context") or ""):
        raise _refuse(f"service {name} builds from {build['context']}, not a folder of the checkout")
    return build


def _build_of(name: str, spec: Model, checkout: Path) -> Build:
    build = check(name, spec["build"])
    _platforms(build)
    context = Path(str(build.get("context") or "."))
    context = context if context.is_absolute() else checkout / context
    if not build_context.inside(context, checkout):
        raise _refuse(f"service {name} builds from {build.get('context')}, not a folder of "
                      "the checkout")
    dockerfile = context / str(build.get("dockerfile") or "Dockerfile")
    if not build_context.inside(dockerfile, context) or dockerfile.is_symlink() or \
            not dockerfile.is_file():
        raise _refuse(f"service {name}'s Dockerfile is not a file inside its build context")
    args = build.get("args") or {}
    args = dict(a.split("=", 1) if "=" in a else (a, "") for a in args) \
        if isinstance(args, list) else args
    return Build(service=name, tag=str(spec["image"]), context=context,
                 dockerfile=dockerfile.relative_to(context).as_posix(),
                 target=build.get("target") or None,
                 args={str(k): "" if v is None else str(v) for k, v in args.items()},
                 labels={str(k): str(v) for k, v in (build.get("labels") or {}).items()})


def take(model: Model, checkout: Path) -> list[Build]:
    """The builds of `model`'s services, each service then given its image, which only the
    walled build makes. ComposeError for a build a job from away may not have."""
    builds = []
    for name, spec in (model.get("services") or {}).items():
        if not spec.get("build"):
            continue
        builds.append(_build_of(name, spec, checkout))
        del spec["build"]
        spec["pull_policy"] = "never"
    return builds


def config_text(sources: Sequence[str] | None) -> str:
    """The builder's buildkitd.toml: the node's Docker mirrors, as the job may use them
    (pull_sources.py keeps only public ones for a job from away), in their order."""
    mirrors = [s for s in (sources or ()) if s != image_sources.HUB]
    if not mirrors:
        return ""
    listed = ", ".join(f'"{m}"' for m in mirrors)
    return f'[registry."docker.io"]\n  mirrors = [{listed}]\n'


def prepare(builds: Sequence[Build], checkout: Path, folder: Path,
            sources: Sequence[str] | None) -> list[str]:
    """Each build's context as a tar in `folder`, and the builder's config; notes for the log."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "buildkitd.toml").write_text(config_text(sources), encoding="utf-8")
    notes = []
    for index, build in enumerate(builds):
        size = build_context.write(build.context, checkout, folder / f"context-{index}.tar")
        notes.append(f"sent from away: service {build.service} is built in a walled builder "
                     f"of the job's own, its context {size // 1024} KiB")
    return notes


def builder_name(network: str) -> str:
    return f"{network}-builder"


def _build_line(builder: str, index: int, build: Build, out: Path) -> str:
    where = f"{CONTEXTS}/{index}"
    folder, _, filename = build.dockerfile.rpartition("/")
    options = ["--opt", f"filename={filename}"]
    if build.target:
        options += ["--opt", f"target={build.target}"]
    for key, value in build.args.items():
        options += ["--opt", f"build-arg:{key}={value}"]
    for key, value in build.labels.items():
        options += ["--opt", f"label:{key}={value}"]
    command = ["docker", "exec", builder, "buildctl", "build", "--progress", "plain",
               "--frontend", "dockerfile.v0", "--local", f"context={where}",
               "--local", f"dockerfile={where}/{folder}".rstrip("/"), *options]
    proxied = " ".join(f'--opt "build-arg:{name}=$mulebox_proxy_url"'
                       for name in walled.PROXY_VARIABLES)
    return (f"{shlex.join(command)} {proxied} --opt build-arg:NO_PROXY=localhost "
            f"--opt build-arg:no_proxy=localhost "
            f"--output {shlex.quote(f'type=docker,name={build.tag},dest=-')} "
            f"> {shlex.quote(str(out))}")


def lines(builds: Sequence[Build], network: str, labels: Sequence[str], folder: Path,
          parent: str | None = None) -> list[str]:
    """The job's lines on the node that make `builds`, after the proxy is up."""
    if not builds:
        return []
    builder, proxy = builder_name(network), walled.proxy_name(network)
    quoted = shlex.quote(builder)
    address = "{{(index .NetworkSettings.Networks " + f'"{network}"' + ").IPAddress}}"
    create = builder_options.run_args(builder, network, labels, folder / "buildkitd.toml",
                                      parent)
    env = " ".join(f'--env "{name}=$mulebox_proxy_url"' for name in walled.PROXY_VARIABLES)
    out = [f"mulebox_proxy_url=http://$(docker inspect --format {shlex.quote(address)} "
           f"{shlex.quote(proxy)}):{walled.PORT}",
           'echo "mulebox: starting the walled builder"',
           f"{shlex.join(create)} {env} --env NO_PROXY=localhost --env no_proxy=localhost "
           f"{shlex.quote(builder_options.IMAGE)} >/dev/null",
           f"for _ in $(seq {WAIT}); do",
           f"  docker exec {quoted} buildctl debug workers >/dev/null 2>&1 && break",
           "  sleep 0.5",
           "done",
           f"docker exec {quoted} buildctl debug workers >/dev/null 2>&1 || {{ "
           f"echo 'mulebox: the walled builder did not start:' >&2; "
           f"docker logs {quoted} 2>&1 | tail -5 >&2; exit 1; }}"]
    python = shlex.quote(sys.executable)
    for index, build in enumerate(builds):
        archive = folder / f"image-{index}.tar"
        tar = shlex.quote(str(folder / f"context-{index}.tar"))
        out += [f"echo {shlex.quote(f'mulebox: building service {build.service}')}",
                f"docker exec -i {quoted} sh -c "
                f"{shlex.quote(f'mkdir -p {CONTEXTS}/{index} && tar -x -C {CONTEXTS}/{index}')}"
                f" < {tar}",
                _build_line(builder, index, build, archive),
                f"{python} -m mulebox.worker.build_archive {shlex.quote(str(archive))} "
                f"{shlex.quote(build.tag)}",
                f"docker load --quiet --input {shlex.quote(str(archive))} >/dev/null",
                f"rm -f {shlex.quote(str(archive))} {tar}"]
    out.append(f"docker rm --force --volumes {quoted} >/dev/null")
    return out
