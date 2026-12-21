"""A compose job sent from away that builds: its contexts, its builder and its lines
(worker/walled_build.py, build_context.py, builder_options.py; M27.8)."""

import os
import tarfile
from pathlib import Path

import pytest

from mulebox.common.compose import ComposeError
from mulebox.worker import build_context, builder_options, walled_build


def checkout(tmp_path):
    root = tmp_path / "src"
    (root / "api").mkdir(parents=True)
    (root / "api" / "Dockerfile").write_text("FROM alpine\n")
    (root / "api" / "app.py").write_text("print(1)\n")
    return root


def model(build):
    return {"services": {"api": {"image": "mulebox-job-01x-1-api", "build": build},
                         "db": {"image": "postgres:17"}}}


def test_a_build_becomes_the_services_own_image_made_walled(tmp_path):
    root = checkout(tmp_path)
    m = model({"context": "api", "target": "test", "args": {"A": "1", "B": None},
               "labels": {"k": "v"}})
    builds = walled_build.take(m, root)
    assert m["services"]["api"] == {"image": "mulebox-job-01x-1-api", "pull_policy": "never"}
    assert builds == [walled_build.Build("api", "mulebox-job-01x-1-api", root / "api",
                                         "Dockerfile", "test", {"A": "1", "B": ""}, {"k": "v"})]


@pytest.mark.parametrize("build, said", [
    ({"context": "api", "additional_contexts": {"x": "/etc"}}, "other build contexts"),
    ({"context": "api", "secrets": ["s"]}, "secrets"),
    ({"context": "api", "network": "host"}, "network host"),
    ({"context": "api", "platforms": ["linux/riscv64"]}, "node's own platform"),
    ({"context": "https://example.com/repo.git"}, "not a folder of the checkout"),
    ({"context": "../.."}, "not a folder of the checkout"),
    ({"context": "api", "dockerfile": "../../outside"}, "not a file inside its build context"),
])
def test_what_a_walled_build_may_not_have_is_refused(tmp_path, build, said):
    with pytest.raises(ComposeError, match=said):
        walled_build.take(model(build), checkout(tmp_path))


def test_a_context_keeps_links_as_links_and_refuses_a_pipe(tmp_path):
    root = checkout(tmp_path)
    (root / "api" / "key").symlink_to("/home/alice/.ssh/id_ed25519")
    tar = tmp_path / "c.tar"
    build_context.write(root / "api", root, tar)
    with tarfile.open(tar) as archive:
        link = archive.getmember("key")
        assert link.issym() and link.linkname == "/home/alice/.ssh/id_ed25519"
        assert archive.getmember("app.py").isfile()
    os.mkfifo(root / "api" / "pipe")
    with pytest.raises(ComposeError, match="device, socket or pipe"):
        build_context.write(root / "api", root, tar)


def test_a_context_linked_out_of_the_checkout_is_refused(tmp_path):
    root = checkout(tmp_path)
    (root / "out").symlink_to(tmp_path)
    with pytest.raises(ComposeError, match="not a folder of the checkout"):
        build_context.write(root / "out", root, tmp_path / "c.tar")


def test_the_builder_has_its_sandboxes_and_nothing_more(tmp_path):
    args = builder_options.run_args("job-builder", "job-net", ["mulebox.job=j"],
                                    tmp_path / "b.toml", "slot-1.slice", restricted=True)
    joined = " ".join(args)
    assert "apparmor=mulebox-builder" in joined and "systempaths=unconfined" in joined
    assert f"seccomp={builder_options.SECCOMP}" in joined and "seccomp=unconfined" not in joined
    assert "--cap-drop ALL" in joined and "no-new-privileges" not in joined
    assert [args[i + 1] for i, a in enumerate(args) if a == "--cap-add"] == ["SETUID", "SETGID"]
    assert args[args.index("--network") + 1] == "job-net"
    assert "--privileged" not in args
    plain = builder_options.run_args("b", "n", [], tmp_path / "b.toml", restricted=False)
    assert not any("apparmor" in a for a in plain)


def test_the_seccomp_profile_ships_and_refuses_what_a_build_never_needs():
    import json
    profile = json.loads(builder_options.SECCOMP.read_text())
    refused = {n for rule in profile["syscalls"] for n in rule["names"]}
    assert {"bpf", "io_uring_setup", "kexec_load", "init_module", "userfaultfd"} <= refused
    assert not {"unshare", "clone", "mount", "pivot_root", "setns"} & refused


def test_the_lines_check_each_image_before_it_is_loaded(tmp_path):
    root = checkout(tmp_path)
    builds = walled_build.take(model({"context": "api"}), root)
    folder = tmp_path / "walled-build"
    notes = walled_build.prepare(builds, root, folder, ["mirror.gcr.io", "docker.io"])
    assert (folder / "context-0.tar").is_file() and "walled builder" in notes[0]
    assert 'mirrors = ["mirror.gcr.io"]' in (folder / "buildkitd.toml").read_text()
    script = "\n".join(walled_build.lines(builds, "job-net", ["mulebox.job=j"], folder))
    assert script.index("build_archive") < script.index("docker load")
    assert "type=docker,name=mulebox-job-01x-1-api,dest=-" in script
    assert '"build-arg:HTTPS_PROXY=$mulebox_proxy_url"' in script
    assert script.rstrip().endswith("docker rm --force --volumes job-net-builder >/dev/null")
    assert builder_options.IMAGE in script and "@sha256:" in builder_options.IMAGE
    assert walled_build.lines([], "job-net", [], folder) == []


def test_no_mirror_no_config():
    assert walled_build.config_text(None) == ""
    assert walled_build.config_text(["docker.io"]) == ""
