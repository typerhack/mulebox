"""The toolchains a job installs on its node, pinned under `toolchain:` (worker/toolchains.py).

node and pnpm came first. A toolchain added later is announced: a worker that can install it
offers `toolchain-<name>`, and a project pinning it needs that, so an older worker, which would
fail the job with "unknown toolchain", never claims one (AGENTS.md, a new feature is announced
by the part that has it).
"""

INSTALLED_BY_JOB = ("node", "pnpm", "go", "uv", "python", "bun")
ANNOUNCED = ("go", "uv", "python", "bun")


def capability(name: str) -> str:
    return f"toolchain-{name}"


OFFERED = tuple(capability(name) for name in ANNOUNCED)


def needed(pinned: dict[str, str]) -> tuple[str, ...]:
    """What a project pinning `pinned` needs a worker to offer for its toolchains."""
    return tuple(capability(name) for name in ANNOUNCED if name in pinned)
