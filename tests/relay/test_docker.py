"""`mulebox relay install --docker` on VPSes in a folder: the release's image by its digest,
checked like the binaries; a thin service around `docker run` with every restriction; no
system user or program; a second install changes nothing; a failure puts all back; the homes
and away mode's end through the image; uninstall takes the image, and the volume with --purge."""

import hashlib
import json

import pytest

from mulebox.common.rust_release import NoRelease
from mulebox.relay import docker, homes, install, paths, state, sudo_rule, uninstall
from mulebox.relay.errors import RelayError
from mulebox.relay.install import Options
from mulebox.relay.system import Done

from .conftest import CDN_RANGES, DOCKER, NAME
from .helpers import tree

VERSION = "1.0.0"
IMAGE = f"{docker.REPOSITORY}@sha256:{'ab' * 32}"


def release(ref: str = IMAGE, version: str = VERSION) -> dict[str, bytes]:
    file = docker.image_file(version)
    body = f"{ref}\n".encode()
    return {file: body, f"{file}.sha256": f"{hashlib.sha256(body).hexdigest()}  {file}\n"
            .encode()}


def get(files):
    def fetch(url):
        file = url.rsplit("/", 1)[1]
        if file not in files:
            raise NoRelease(f"{url} does not exist")
        return files[file]
    return fetch


def opts(**given) -> Options:
    given.setdefault("name", NAME)
    return Options(docker=True, **given)


def make(vps, files=None, **given):
    return install.make_plan(opts(**given), vps, VERSION, fetch_ips=lambda url: CDN_RANGES,
                             get=get(files or release()))[0]


def run(vps, files=None, expect=None, **given):
    return install.install(opts(**given), vps, VERSION, lambda line: None, expect=expect,
                           fetch_ips=lambda url: CDN_RANGES, get=get(files or release()))


def at(vps, path):
    return vps.layout.at(path)


def test_the_service_runs_the_pinned_image_with_every_restriction(docker_vps, pem):
    docker_vps.programs.add(sudo_rule.VISUDO)
    run(docker_vps, cert=pem[0], key=pem[1], owner="alice")
    service = at(docker_vps, paths.UNIT).read_text()
    start = next(ln for ln in service.splitlines() if ln.startswith("ExecStart="))
    for part in ("--rm", "--pull never", "--read-only", "--cap-drop ALL",
                 "--security-opt no-new-privileges", "--user 65532:65532", "--network host",
                 f"-v mulebox-relay:{paths.STATE}", f"-v {paths.SETTINGS}:{paths.SETTINGS}:ro",
                 f" {IMAGE} serve --config {paths.SETTINGS}"):
        assert part in start, part
    assert "Restart=on-failure" in service and paths.MARK in service
    assert json.loads(at(docker_vps, paths.SETTINGS).read_text())["listen"] == "127.0.0.1:8478"
    assert docker_vps.images[docker.LOCAL] == docker_vps.images[IMAGE]
    assert docker.VOLUME in docker_vps.volumes
    assert not docker_vps.commands("useradd") and not at(docker_vps, paths.BINARY).exists()
    assert not at(docker_vps, paths.STATE).exists()
    record = json.loads(at(docker_vps, paths.INSTALLED).read_text())
    assert record["docker"] and record["image"] == IMAGE and not record["made_user"]
    rule = at(docker_vps, sudo_rule.PATH).read_text()
    assert (f"alice ALL=(root) NOPASSWD: {DOCKER} run -i --rm --pull never --read-only "
            "--cap-drop ALL --security-opt no-new-privileges --user 65532\\:65532 -v "
            "mulebox-relay\\:/var/lib/mulebox-relay --network none mulebox-relay\\:installed "
            "--state /var/lib/mulebox-relay until\n") in rule
    assert not [r for r in docker_vps.ran if r[:2] == ("systemctl", "start")]


def test_a_second_install_changes_nothing_and_plan_shows_the_same(docker_vps, pem):
    shown = make(docker_vps, cert=pem[0], key=pem[1])
    pulls = [s for s in shown.steps if s.argv[1:2] == ("pull",)]
    assert pulls and pulls[0].maybe
    run(docker_vps, expect=shown.digest, cert=pem[0], key=pem[1])
    before, docker_vps.ran = tree(docker_vps), []
    assert run(docker_vps, cert=pem[0], key=pem[1]).steps == []
    assert tree(docker_vps) == before


def test_plan_without_root_lists_dockers_steps_as_maybe_with_the_same_digest(docker_vps, pem):
    root = make(docker_vps, cert=pem[0], key=pem[1])
    docker_vps.docker_denied, docker_vps.root_user = True, False
    shown = make(docker_vps, cert=pem[0], key=pem[1])
    assert shown.digest == root.digest and not shown.refusals
    assert any("root only" in w for w in shown.warnings)


def test_an_upgrade_pulls_the_new_image_restarts_and_removes_the_old(docker_vps, pem):
    run(docker_vps, cert=pem[0], key=pem[1])
    new = f"{docker.REPOSITORY}@sha256:{'cd' * 32}"
    docker_vps.ran = []
    run(docker_vps, files=release(new), cert=pem[0], key=pem[1])
    ran = docker_vps.ran
    assert (DOCKER, "pull", new) in ran
    restart = ran.index(("systemctl", "try-restart", paths.SERVICE))
    assert ran.index((DOCKER, "image", "rm", IMAGE)) > restart
    assert new in at(docker_vps, paths.UNIT).read_text()


def test_a_failed_step_puts_back_the_image_and_the_volume(docker_vps, pem):
    before = tree(docker_vps)
    docker_vps.answers["nginx -t"] = [Done(0), Done(1, err="emerg: bad")]
    with pytest.raises(RelayError) as caught:
        run(docker_vps, cert=pem[0], key=pem[1])
    assert "put back" in str(caught.value)
    assert tree(docker_vps) == before
    assert docker_vps.images == {} and docker_vps.volumes == set()


def test_what_cannot_be_is_refused(docker_vps):
    with pytest.raises(RelayError) as caught:
        make(docker_vps, files=release("docker.io/someone/relay:latest"))
    assert caught.value.error_code == "relay.docker"
    with pytest.raises(RelayError) as caught:
        make(docker_vps, files={"none": b""})
    assert caught.value.error_code == "relay.docker"
    with pytest.raises(RelayError) as caught:
        make(docker_vps, binary="/tmp/relay")
    assert caught.value.error_code == "usage.invalid"
    plan = make(docker_vps, image="mulebox-relay:try")
    assert plan.refusals[0]["code"] == "relay.docker"  # a given image must be here already
    docker_vps.images["mulebox-relay:try"] = "sha256:1"
    assert not make(docker_vps, image="mulebox-relay:try").refusals
    docker_vps.programs.discard("docker")
    at(docker_vps, DOCKER).unlink()
    assert make(docker_vps).refusals[0]["code"] == "relay.docker"


def test_a_switch_between_program_and_docker_is_refused(docker_vps, pem):
    run(docker_vps, cert=pem[0], key=pem[1])
    shown = install.make_plan(Options(name=NAME, cert=pem[0], key=pem[1],
                                      binary=str(docker_vps.layout.root / "built-relay")),
                              docker_vps, VERSION, fetch_ips=lambda url: CDN_RANGES)[0]
    assert shown.refusals[0]["code"] == "relay.conflict"


def test_homes_and_on_go_through_the_image_and_the_volume(docker_vps, pem):
    run(docker_vps, cert=pem[0], key=pem[1])
    docker_vps.ran.clear()
    assert homes.add(docker_vps, "home-1").startswith("mbh1_token_")
    (call,) = [r for r in docker_vps.ran if "home" in r]
    assert call[:2] == (DOCKER, "run") and "--network" in call and docker.LOCAL in call
    assert call[-3:] == ("home", "add", "home-1")
    until = at(docker_vps, "/var/lib/docker/volumes/mulebox-relay/_data/until")
    until.write_text("1\n")
    docker_vps.told.clear()
    state.switch(docker_vps, True)
    assert docker_vps.told == ["no end\n"] and until.exists(), "by the image, under the relay's lock"
    docker_vps.answers[f"{DOCKER} run"] = Done(2, err="usage: mulebox-relay ...")
    state.switch(docker_vps, True)
    assert not until.exists(), "an older image refuses the word"


def test_uninstall_takes_the_image_and_with_purge_the_volume(docker_vps, pem):
    before = tree(docker_vps)
    run(docker_vps, cert=pem[0], key=pem[1])
    uninstall.uninstall(docker_vps, lambda line: None)
    assert docker_vps.images == {} and docker_vps.volumes == {docker.VOLUME}
    run(docker_vps, cert=pem[0], key=pem[1])
    uninstall.uninstall(docker_vps, lambda line: None, purge=True)
    assert docker_vps.images == {} and docker_vps.volumes == set()
    after = tree(docker_vps)
    assert {k for k in after if k not in before} == set()
