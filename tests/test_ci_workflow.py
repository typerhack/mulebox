"""The repository's workflow stays safe for a public repository, and on the minimum Python.

This keeps honest edits honest. It cannot stop a hostile pull request, which can change this
test too: that protection is the runner's own, an isolated runner that refuses anyone else's
run before any step and runs each job in a fresh container (docs/releasing.md).
"""

import importlib.util
import json
import re
import tomllib
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((REPO / ".github" / "workflows").glob("*.yml"))
FULL_COMMIT = re.compile(r"^[\w./-]+@[0-9a-f]{40}$")


def load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["on"] = data.pop(True)  # YAML reads the key `on` as a boolean
    return data


def steps(workflow: dict) -> list[dict]:
    return [step for job in workflow["jobs"].values() for step in job["steps"]]


def test_there_is_a_workflow():
    assert WORKFLOWS


OWNER_ROUTE = (
    "${{ github.triggering_actor == github.repository_owner "
    "&& (github.event_name != 'pull_request' "
    "|| github.event.pull_request.head.repo.full_name == github.repository) "
    "&& fromJSON(vars.CI_RUNS_ON || '[\"self-hosted\",\"Linux\",\"X64\",\"mulebox-ci\"]') "
    "|| 'ubuntu-24.04' }}")


GATE_ROUTE = OWNER_ROUTE.replace("CI_RUNS_ON", "CI_GATE_RUNS_ON").replace(
    '"mulebox-ci"', '"mulebox-gate"')  # the runner kept for the question job


GITHUB_MACHINE = re.compile(r"(ubuntu|macos)-[\d.]+(-arm|-intel)?")
RELEASES = {"release.yml", "binaries.yml"}
RERUN = "ci-rerun.yml"  # the one workflow_run, held to its own rules below


def machines(job: dict) -> list[str]:
    """The machines a job runs on, each of a matrix's too."""
    if job["runs-on"] != "${{ matrix.os }}":
        return [job["runs-on"]]
    matrix = job["strategy"]["matrix"]
    return matrix.get("os") or [entry["os"] for entry in matrix["include"]]


def test_self_hosted_only_for_the_owners_own_runs():
    """A GitHub machine, or exactly the route that sends a fork's pull request and any other
    account's run there; a release never runs on the node."""
    for path in WORKFLOWS:
        for name, job in load(path)["jobs"].items():
            machine = job["runs-on"]
            if path.name in RELEASES or "self-hosted" not in str(machine):
                assert all(GITHUB_MACHINE.fullmatch(m) for m in machines(job)), (path, name)
            elif name == "mulebox-gate":
                assert machine == GATE_ROUTE, (path, name)
            else:
                assert machine == OWNER_ROUTE, (path, name)


def test_no_trigger_gives_a_fork_secrets_or_write_access():
    for path in WORKFLOWS:
        if path.name != RERUN:
            assert not {"pull_request_target", "workflow_run"} & set(load(path)["on"]), path


def test_the_rerun_workflow_stays_narrow():
    """It runs with a token that may rerun jobs, so it runs no code of the repository's, takes no
    event value into its script except through env, never acts for a fork, and reruns only jobs
    GitHub never started (ci-rerun.yml)."""
    workflow = load(REPO / ".github" / "workflows" / RERUN)
    assert workflow["on"] == {"workflow_run": {"workflows": ["ci"], "types": ["completed"]}}
    assert workflow["permissions"] == {"contents": "read"}
    (job,) = workflow["jobs"].values()
    assert job["permissions"] == {"actions": "write"}
    assert "head_repository.full_name == github.repository" in job["if"]
    assert "run_attempt < 3" in job["if"]
    for step in job["steps"]:
        assert "uses" not in step
        assert "${{" not in step["run"]
    script = "\n".join(step["run"] for step in job["steps"])
    assert "not acquired by Runner" in script and "--failed" in script
    assert '"$stranded" -ne "$total"' in script  # a real failure is never retried
    assert '"$latest" != "$RUN"' in script  # nor a run a newer one replaced


def test_the_token_is_read_only_and_not_kept():
    for path in WORKFLOWS:
        workflow = load(path)
        assert workflow["permissions"] == {"contents": "read"}, path
        if path.name == RERUN:
            continue  # checks out nothing (test_the_rerun_workflow_stays_narrow)
        checkouts = [s for s in steps(workflow) if s.get("uses", "").startswith("actions/checkout")]
        assert checkouts and all(s["with"]["persist-credentials"] is False for s in checkouts)


def test_actions_are_pinned_to_a_full_commit():
    for path in WORKFLOWS:
        for step in steps(load(path)):
            assert "uses" not in step or FULL_COMMIT.match(step["uses"]), step


def test_it_runs_the_gate_on_the_minimum_python():
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    minimum = pyproject["project"]["requires-python"].removeprefix(">=")
    workflow = load(REPO / ".github" / "workflows" / "ci.yml")
    assert workflow["jobs"]["test"]["strategy"]["matrix"]["python"][0] == minimum
    commands = " ".join(step.get("run", "") for step in steps(workflow))
    assert "tools/check_line_counts.py" in commands and "pytest" in commands


def test_the_suite_also_runs_on_a_mac():
    mac = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]["macos"]
    assert mac["runs-on"].startswith("macos-")
    assert any("pytest" in step.get("run", "") for step in mac["steps"])


def test_the_web_front_end_has_its_own_gate_and_is_built_into_a_release():
    web = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]["web"]
    commands = [step.get("run", "") for step in web["steps"]]
    assert web["defaults"]["run"]["working-directory"] == "web"
    for needed in ("npm ci", "npm run lint", "npm run typecheck", "npm test", "npm run build"):
        assert any(needed in command for command in commands), needed
    scripts = json.loads((REPO / "web" / "package.json").read_text(encoding="utf-8"))["scripts"]
    assert "check-classes.mjs" in scripts["lint"]  # no value typed in beside the design tokens
    names = [step.get("name") for step in load(REPO / ".github" / "workflows" / "release.yml")["jobs"]["build"]["steps"]]
    assert names.index("Build the dashboard front end") < names.index("Build")


def test_web_packages_are_pinned_to_exact_versions():
    package = json.loads((REPO / "web" / "package.json").read_text(encoding="utf-8"))
    for group in ("dependencies", "devDependencies"):
        for name, version in package[group].items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), (name, version)
    assert (REPO / "web" / "package-lock.json").is_file()


def test_a_release_runs_on_tags_alone_and_only_its_publish_job_can_prove_who_it_is():
    workflow = load(REPO / ".github" / "workflows" / "release.yml")
    assert workflow["on"] == {"push": {"tags": ["v*"]}}
    build, publish = workflow["jobs"]["build"], workflow["jobs"]["publish"]
    assert "permissions" not in build and publish["permissions"] == {"id-token": "write"}
    assert publish["environment"]["name"] == "pypi"  # the name PyPI's trusted publisher holds
    assert all("run" not in step and "checkout" not in step["uses"] for step in publish["steps"])
    assert publish["steps"][-1]["uses"].startswith("pypa/gh-action-pypi-publish@")
    assert publish["steps"][-1]["with"] == {"skip-existing": True}  # a tag pushed again passes
    tokens = [name for name, job in workflow["jobs"].items()
              for step in job["steps"] if "GH_TOKEN" in step.get("env", {})]
    assert tokens == ["github"]  # only the job that puts the wheel on the release


def test_the_wheel_is_attested_and_put_on_the_release_by_jobs_that_run_no_repository_code():
    jobs = load(REPO / ".github" / "workflows" / "release.yml")["jobs"]
    attest, github = jobs["attest"], jobs["github"]
    assert attest["permissions"] == {"contents": "read", "id-token": "write",
                                     "attestations": "write"}
    assert attest["steps"][-1]["uses"].startswith("actions/attest-build-provenance@")
    assert attest["steps"][-1]["with"] == {"subject-path": "dist/*.whl"}
    assert github["permissions"] == {"contents": "write"} and set(github["needs"]) == {"attest", "publish"}
    for job in (attest, github):
        assert not [s for s in job["steps"] if "checkout" in s.get("uses", "")]
        assert job["steps"][0]["uses"].startswith("actions/download-artifact@")
    upload = github["steps"][-1]["run"]
    assert "gh release upload" in upload and "grep -qxF" in upload  # never replaces a file


def test_a_release_checks_its_tag_and_that_the_wheel_holds_the_dashboard():
    build = load(REPO / ".github" / "workflows" / "release.yml")["jobs"]["build"]
    names = [step.get("name") for step in build["steps"]]
    assert names.index("The tag is the version") < names.index("Build") < names.index("Try it")
    tried = build["steps"][names.index("Try it")]["run"]
    assert "mulebox/dashboard/app/index.html" in tried and "--version" in tried


def test_the_readme_on_pypi_links_to_the_release_on_github():
    spec = importlib.util.spec_from_file_location("pypi_readme", REPO / "tools" / "pypi_readme.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    text = ('[Install](docs/install.md#2-install-on-the-dev-machine) ![q](docs/images/queue-dark.png) '
            '<img src="docs/images/phone-dark.png"> [web](https://example.com) [up](#install)')
    assert tool.absolute(text, "v1.1.0") == (
        "[Install](https://github.com/typerhack/mulebox/blob/v1.1.0/docs/install.md#2-install-on-the-dev-machine) "
        "![q](https://raw.githubusercontent.com/typerhack/mulebox/v1.1.0/docs/images/queue-dark.png) "
        '<img src="https://raw.githubusercontent.com/typerhack/mulebox/v1.1.0/docs/images/phone-dark.png"> '
        "[web](https://example.com) [up](#install)")
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"\]\((?!https?:|#)|(?:src|srcset|href)=\"(?!https?:|#)",
                         tool.absolute(readme, "v1.0.0"))
    build = load(REPO / ".github" / "workflows" / "release.yml")["jobs"]["build"]
    names = [step.get("name") for step in build["steps"]]
    assert names.index("Point the README's links at GitHub") < names.index("Build")


def test_docs_alone_run_nothing_and_code_always_runs():
    on = load(REPO / ".github" / "workflows" / "ci.yml")["on"]
    ignored = on["push"]["paths-ignore"]
    assert on["pull_request"]["paths-ignore"] == ignored
    for pattern in ignored:  # never code: no `*.md` that would reach the packaged SKILL.md
        assert "/" not in pattern or pattern.startswith("docs/"), pattern
        assert pattern.endswith((".md", ".html")) or pattern in ("LICENSE", "VERSION"), pattern
    local = yaml.safe_load((REPO / ".mulebox.yml").read_text(encoding="utf-8"))["ignore_changes"]
    assert [p.replace("**/", "") for p in ignored] == local  # mulebox check skips the same files


def test_a_stalled_cache_download_gives_up_in_a_minute():
    # Over the node's slow link a cache restore stalled for actions/cache's default 10 minutes
    # (roadmap M23.11); the whole workflow keeps the wait to one minute.
    ci = load(REPO / ".github" / "workflows" / "ci.yml")
    assert ci["env"]["SEGMENT_DOWNLOAD_TIMEOUT_MINS"] == 1


def test_node_runs_use_the_places_own_package_caches():
    # On the node, npm and pip keep their downloads in the place's volume (place_container.py);
    # GitHub's cache storage, slow over the node's link, is used only on GitHub's machines.
    ci = load(REPO / ".github" / "workflows" / "ci.yml")
    for job in ("test", "web"):
        caches = [step["with"]["cache"] for step in ci["jobs"][job]["steps"]
                  if "with" in step and "cache" in step["with"]]
        assert caches and all("runner.environment == 'github-hosted'" in c for c in caches), job


def test_the_rust_parts_are_checked_on_every_system_and_chip():
    job = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]["rust"]
    assert set(machines(job)) == {"ubuntu-24.04", "ubuntu-24.04-arm", "macos-15"}
    commands = [step.get("run", "") for step in job["steps"]]
    assert "cargo fmt --all --check" in commands
    assert any("clippy" in c and "-D warnings" in c and "--locked" in c for c in commands)
    assert any(c.startswith("cargo test") and "--locked" in c for c in commands)


def test_the_mac_binaries_are_cross_built_and_read_on_linux():
    """No release waits for a Mac (the owner's decision, 2026-12-19): both macOS targets are built
    on Linux with cargo-zigbuild from hashed pins, and their headers read, in CI and the release."""
    ci = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]["rust-mac"]
    release = load(REPO / ".github" / "workflows" / "binaries.yml")["jobs"]["build"]
    mac = [e for e in release["strategy"]["matrix"]["include"] if "apple" in e["target"]]
    assert {e["target"] for e in mac} == {e["target"] for e in ci["strategy"]["matrix"]["include"]}
    assert all(e["os"] == "ubuntu-24.04" for e in mac) and ci["runs-on"] == "ubuntu-24.04"
    for job in (ci, release):
        script = "\n".join(step.get("run", "") for step in job["steps"])
        assert "--require-hashes -r .github/mac-cross-requirements.txt" in script
        assert "cargo zigbuild" in script and "tools/macho_check.py" in script
    pins = (REPO / ".github" / "mac-cross-requirements.txt").read_text(encoding="utf-8")
    assert pins.count("==") == pins.count("--hash=sha256:") == 2


def test_rust_dependencies_are_checked():
    job = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]["rust-deps"]
    deny = [s for s in job["steps"] if s.get("uses", "").startswith("EmbarkStudios/cargo-deny-action@")]
    assert deny and all(part in deny[0]["with"]["command"]
                        for part in ("advisories", "licenses", "bans", "sources"))


def test_binaries_are_built_with_provenance_and_never_for_a_pull_request():
    workflow = load(REPO / ".github" / "workflows" / "binaries.yml")
    assert set(workflow["on"]) == {"push", "workflow_dispatch"}
    job = workflow["jobs"]["build"]
    assert job["permissions"] == {"contents": "read", "id-token": "write", "attestations": "write"}
    uses = [step.get("uses", "") for step in job["steps"]]
    assert any(u.startswith("actions/attest-build-provenance@") for u in uses)
    targets = {entry["target"] for entry in job["strategy"]["matrix"]["include"]}
    assert targets == {"x86_64-unknown-linux-musl", "aarch64-unknown-linux-musl",
                       "aarch64-apple-darwin", "x86_64-apple-darwin"}


def test_binaries_go_on_the_tags_release_from_a_job_that_runs_no_code():
    from mulebox.common import rust_release

    workflow = load(REPO / ".github" / "workflows" / "binaries.yml")
    job = workflow["jobs"]["publish"]
    assert job["needs"] == ["build", "image", "notes"]
    assert job["if"] == "startsWith(github.ref, 'refs/tags/v')"
    # The notes job runs the repository's script, so it may only read (tools/release_notes.py).
    assert workflow["jobs"]["notes"]["permissions"] == {"contents": "read"}
    assert job["permissions"] == {"contents": "write"}
    uses = [step.get("uses", "") for step in job["steps"]]
    assert not any(u.startswith("actions/checkout") for u in uses)
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert "sha256sum --check" in script and "--clobber" not in script
    # The builds setup downloads (common/rust_release.py) are the ones the workflow makes.
    built = {entry["target"] for entry in workflow["jobs"]["build"]["strategy"]["matrix"]["include"]}
    assert set(rust_release.TARGETS.values()) == built


def test_the_relays_image_is_made_from_the_attested_binaries_and_named_by_digest():
    from mulebox.relay import docker

    workflow = load(REPO / ".github" / "workflows" / "binaries.yml")
    job = workflow["jobs"]["image"]
    assert job["needs"] == "build" and job["if"] == "startsWith(github.ref, 'refs/tags/v')"
    assert job["permissions"] == {"contents": "read", "packages": "write", "id-token": "write",
                                  "attestations": "write"}
    script = "\n".join(step.get("run", "") for step in job["steps"])
    assert "sha256sum --check" in script and "cargo" not in script
    assert docker.REPOSITORY in script and docker.image_file("$version") in script
    attest = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/attest-"))
    assert attest["with"]["subject-name"] == docker.REPOSITORY
    assert attest["with"]["push-to-registry"] is True
    dockerfile = (REPO / "crates" / "mulebox-relay" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM scratch" in dockerfile
    assert not any(line.startswith("RUN") for line in dockerfile.splitlines())
    assert f"USER {docker.UID}:{docker.UID}" in dockerfile


def test_rust_and_web_run_only_when_a_push_touches_them():
    ci = load(REPO / ".github" / "workflows" / "ci.yml")
    check = ci["jobs"]["changed"]
    for name, output in (("rust", "rust"), ("rust-mac", "rust"), ("web", "web")):
        assert ci["jobs"][name]["needs"] == "changed"
        assert ci["jobs"][name]["if"] == f"needs.changed.outputs.{output} == 'true'"
    script = next(step["run"] for step in check["steps"] if step.get("id") == "diff")
    for watched in ("crates/", "Cargo\\.(toml|lock)", "rust-toolchain\\.toml", "deny\\.toml",
                    "\\.github/workflows/ci\\.yml", "web/", "docs/design-system/tokens\\.css"):
        assert watched in script
    assert script.index("rust=true web=true") < script.index("git diff")  # any doubt runs them
    # The release builds every target every time, whatever changed.
    binaries = load(REPO / ".github" / "workflows" / "binaries.yml")
    assert "if" not in binaries["jobs"]["build"]


def test_ci_asks_the_node_and_skips_only_what_its_check_covers():
    """M34.4: the question job, the 3.12 run skipped on its yes, one last check."""
    jobs = load(REPO / ".github" / "workflows" / "ci.yml")["jobs"]
    gate = jobs["mulebox-gate"]  # the id the node's quick place knows (coordinator/gate_job.py)
    assert gate["runs-on"] == GATE_ROUTE and gate["outputs"]["passed"]
    assert jobs["macos"]["steps"][1]["with"]["python-version"] == "3.13"  # the newest, there alone
    assert "mulebox passed check" in gate["steps"][-1]["run"]
    assert 'echo "passed=false"' in gate["steps"][-1]["run"]  # GitHub's machines: no mulebox
    assert jobs["test"]["needs"] == "mulebox-gate"
    assert jobs["test"]["if"] == ("${{ !cancelled() && needs.mulebox-gate.outputs.passed "
                                  "!= 'true' }}")
    done = jobs["ci-done"]
    assert done["needs"] == ["mulebox-gate", "test"] and done["if"] == "${{ always() }}"


def test_no_job_works_longer_than_five_minutes():
    """AGENTS.md, Tests. On the node GitHub's limit on a job counts its wait for a slot, so the job has
    room for that and its long steps carry the limit; elsewhere the job itself does."""
    for name, job in load(REPO / ".github" / "workflows" / "ci.yml")["jobs"].items():
        if "self-hosted" not in job["runs-on"]:
            assert job["timeout-minutes"] <= 5, name
            continue
        assert job["timeout-minutes"] == 60, name
        limits = [step["timeout-minutes"] for step in job["steps"] if "timeout-minutes" in step]
        assert limits and sum(limits) < 5, name
