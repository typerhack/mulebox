"""worker/image_pull.py: a job's images pulled down its sources, in its script (M16.17)."""

import os
import subprocess

from mulebox.common.status import IMAGES
from mulebox.worker import image_pull, pull_failure

FAKE_DOCKER = r"""#!/bin/sh
# a Docker that has what $DIR/have lists, and serves pulls of what $DIR/serves lists
echo "$*" >> "$DIR/calls"
case "$1 $2" in
  "image inspect") grep -qxF "$3" "$DIR/have" ;;
  "image rm") grep -vxF "$3" "$DIR/have" > "$DIR/h"; mv "$DIR/h" "$DIR/have" ;;
  "pull --quiet") grep -qxF "$3" "$DIR/serves" || { cat "$DIR/says" >&2; exit 1; }
                  echo "$3" >> "$DIR/have" ;;
  tag*) echo "$3" >> "$DIR/have" ;;
esac
"""


def run(tmp_path, images, sources, have=(), serves=(), says="manifest unknown"):
    (tmp_path / "docker").write_text(FAKE_DOCKER)
    os.chmod(tmp_path / "docker", 0o755)
    (tmp_path / "have").write_text("".join(f"{i}\n" for i in have))
    (tmp_path / "serves").write_text("".join(f"{i}\n" for i in serves))
    (tmp_path / "calls").write_text("")
    (tmp_path / "says").write_text(f"{says}\n")
    script = "set -e\n" + "\n".join(image_pull.lines(images, sources)) + "\necho done\n"
    done = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=20,
                          env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}",
                               "DIR": str(tmp_path)})
    return done, (tmp_path / "have").read_text().split()


def test_docker_hub_alone_adds_no_lines():
    assert image_pull.lines(["postgres:16"], ["docker.io"]) == []
    assert image_pull.lines(["postgres:16"], None) == []
    assert image_pull.lines(["ghcr.io/a/b:1"], ["docker.io", "m.example.com"]) == []


def test_an_image_docker_hub_lacks_comes_from_the_mirror_under_its_own_name(tmp_path):
    done, have = run(tmp_path, ["postgres:16"], ["docker.io", "m.example.com"],
                     serves=["m.example.com/library/postgres:16"])
    assert done.returncode == 0 and done.stdout.endswith("done\n")
    assert "mulebox: image postgres:16 from m.example.com (not from Docker Hub)" in done.stdout
    assert have == ["postgres:16"]  # the mirror's name taken off again


def test_the_first_source_that_has_it_wins_and_one_on_the_node_is_not_pulled(tmp_path):
    done, have = run(tmp_path, ["redis:7", "node:20"], ["docker.io", "m.example.com"],
                     have=["node:20"], serves=["redis:7", "m.example.com/library/redis:7"])
    assert "mulebox: image redis:7 from Docker Hub\n" in done.stdout
    assert "m.example.com" not in (tmp_path / "calls").read_text()
    assert "pull --quiet node:20" not in (tmp_path / "calls").read_text()
    assert sorted(have) == ["node:20", "redis:7"]


def test_an_image_no_source_has_fails_the_job_naming_the_sources(tmp_path):
    done, _ = run(tmp_path, ["postgres:16"], ["docker.io", "m.example.com"])
    assert done.returncode != 0 and "done" not in done.stdout
    assert "none of its sources had it (tried Docker Hub m.example.com)" in done.stderr
    assert "manifest unknown" in done.stderr


def test_a_source_out_of_reach_reads_as_the_network_not_as_a_failed_check(tmp_path):
    done, _ = run(tmp_path, ["postgres:16"], ["docker.io", "m.example.com"],
                  says="dial tcp: lookup registry-1.docker.io: no such host")
    last = done.stderr.splitlines()[-1]
    assert done.returncode != 0 and "(tried Docker Hub m.example.com)" in last
    assert pull_failure.network_failed(IMAGES, last)
