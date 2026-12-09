"""`mulebox init` on a bun project: bun installs, runs its scripts, and is pinned."""

import json

from .test_init import _init, project  # noqa: F401 (a fixture)


def test_a_bun_project_is_pinned_and_run_with_bun(project):  # noqa: F811
    (project / "package.json").write_text(json.dumps({"packageManager": "bun@1.4.5",
                                                      "scripts": {"test": "bun test"}}))
    (project / "bun.lock").write_text("{}\n")
    config = _init(project)
    assert config.toolchain.get("bun") == "1.4.5" and "toolchain-bun" in config.all_needs
    assert config.setup == "bun install --frozen-lockfile"
    assert config.jobs["check"] == "bun run test"
