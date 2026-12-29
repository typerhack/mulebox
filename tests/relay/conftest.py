"""A VPS in a folder: a stand-in System that records the commands it is asked to run and answers
them as a real Ubuntu VPS would, with nginx running unless told otherwise; and a real
self-signed certificate for the relay's name."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from mulebox.relay import paths
from mulebox.relay.system import Done, System

NAME = "m.example.com"
VPS_IP = "203.0.113.7"
CDN_IP = "198.51.100.9"  # in the stand-in Cloudflare range below
CDN_RANGES = "198.51.100.0/24\n"
DOCKER = "/usr/bin/docker"


@dataclass
class FakeVps(System):
    root_user: bool = True
    system_kind: str = "Linux"
    programs: set[str] = field(default_factory=lambda: {"nginx", "certbot"})
    active: set[str] = field(default_factory=lambda: {"nginx"})
    dns: dict[str, list[str]] = field(default_factory=lambda: {NAME: [VPS_IP]})
    own: list[str] = field(default_factory=lambda: [VPS_IP])
    answers: dict[str, Done | list[Done]] = field(default_factory=dict)
    ran: list[tuple[str, ...]] = field(default_factory=list)
    users: set[str] = field(default_factory=set)
    version: str = "1.0.0"
    images: dict[str, str] = field(default_factory=dict)   # Docker's, name -> id
    volumes: set[str] = field(default_factory=set)
    docker_denied: bool = False  # Docker answers root only, and this is not root
    called: str = "/home/alice/.local/bin/mulebox"
    told: list[str] = field(default_factory=list)  # what commands were given on stdin

    def is_root(self) -> bool:
        return self.root_user

    def called_as(self) -> str:
        return self.called

    def kind(self) -> str:
        return self.system_kind

    def machine(self) -> str:
        return "x86_64"

    def has(self, program: str) -> bool:
        return program in self.programs

    def has_systemd(self) -> bool:
        return True

    def which(self, program: str) -> str | None:
        return f"/usr/bin/{program}" if program in self.programs else None

    def resolve(self, name: str) -> list[str]:
        return self.dns.get(name, [])

    def own_addresses(self) -> list[str]:
        return list(self.own)

    def run(self, argv, *, user=None, changes=True, stdin=None) -> Done:
        argv = tuple(argv)
        if stdin is not None:
            self.told.append(stdin)
        self.ran.append(argv + ((f"as:{user}",) if user else ()))
        for key, answer in self.answers.items():
            if " ".join(argv).startswith(key):
                if isinstance(answer, list):  # one answer per call, the last one kept
                    return answer.pop(0) if len(answer) > 1 else answer[0]
                return answer
        if argv[0] == DOCKER:
            return self._docker(argv[1:])
        if argv[:2] == ("id", "-u"):
            return Done(0 if argv[2] in self.users else 1)
        if argv[:2] == ("systemctl", "is-active"):
            return Done(0, "active\n") if argv[2] in self.active else Done(3, "inactive\n")
        if argv[0] == "useradd":
            self.users.add(argv[-1])
        if argv[0] == "userdel":
            self.users.discard(argv[-1])
        if argv[:1] == (paths.BINARY,) and argv[1:] == ("--version",):
            here = self.layout.at(paths.BINARY)
            return Done(0, f"mulebox-relay {self.version}\n") if here.exists() else Done(127)
        if argv[0] == "certbot" and argv[1] == "certonly":
            name = argv[argv.index("-d") + 1]
            live = self.layout.at(f"{paths.LETSENCRYPT}/{name}")
            live.mkdir(parents=True)
            shutil.copy(self.layout.root / "origin.crt", live / "fullchain.pem")
            shutil.copy(self.layout.root / "origin.key", live / "privkey.pem")
        return Done(0)

    def _docker(self, args: tuple[str, ...]) -> Done:
        """Docker as far as the relay's install asks it."""
        if self.docker_denied:
            return Done(1, err="permission denied while trying to connect to the Docker daemon")
        if args[0] == "version":
            return Done(0, "29.0.0\n")
        if args[:2] == ("image", "inspect"):
            found = self.images.get(args[-1])
            return Done(0, found + "\n") if found else Done(1, err=f"Error: No such image: "
                                                                    f"{args[-1]}")
        if args[0] == "pull":
            self.images[args[1]] = "sha256:" + format(abs(hash(args[1])), "x")
        if args[0] == "tag":
            self.images[args[2]] = self.images.get(args[1], args[1])
        if args[:2] == ("image", "rm"):
            for name in args[2:]:
                self.images.pop(name, None)
        if args[:2] == ("volume", "inspect"):
            if args[-1] not in self.volumes:
                return Done(1, err="Error response from daemon: get x: no such volume")
            return Done(0, "/var/lib/docker/volumes/mulebox-relay/_data\n")
        volume = self.layout.at("/var/lib/docker/volumes/mulebox-relay")
        if args[:2] == ("volume", "create"):
            self.volumes.add(args[-1])
            (volume / "_data").mkdir(parents=True)
        if args[:2] == ("volume", "rm"):
            self.volumes.discard(args[-1])
            shutil.rmtree(volume, ignore_errors=True)
        if args[:2] == ("container", "inspect"):
            return Done(1, err="Error: No such container")
        if args[0] == "run" and "home" in args:
            return Done(0, '{"homes": []}\n' if "list" in args else "mbh1_token\n")
        return Done(0)

    def commands(self, first: str) -> list[tuple[str, ...]]:
        return [r for r in self.ran if r[0] == first]

    def changing(self) -> list[tuple[str, ...]]:
        """The commands run that change the VPS (not the ones that only read)."""
        reads = {("id",), ("systemctl", "is-active"), ("ss",), ("ip",), (paths.BINARY,)}
        return [r for r in self.ran if r[:1] not in reads and r[:2] not in reads]


def make_cert(folder: Path, name: str = NAME) -> tuple[str, str]:
    if shutil.which("openssl") is None:
        pytest.skip("openssl is needed to make a test certificate")
    cert, key = folder / "origin.crt", folder / "origin.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
                    "ec_paramgen_curve:prime256v1", "-nodes", "-days", "30", "-subj",
                    f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}", "-keyout", str(key),
                    "-out", str(cert)], check=True, capture_output=True)
    return str(cert), str(key)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """No relay test reaches Cloudflare or any name: each gives what it needs."""

    def refuse(url):
        raise AssertionError(f"a test fetched {url}")

    monkeypatch.setattr("mulebox.relay.cloudflare.fetch", refuse)


@pytest.fixture(autouse=True)
def roots_files_are_ours(monkeypatch):
    """The tests are not root: a file they make stands for root's (tests/relay/test_decoy.py has the real rule)."""
    monkeypatch.setattr("mulebox.relay.decoy.OWNER", os.getuid())


@pytest.fixture
def vps(tmp_path: Path) -> FakeVps:
    (tmp_path / "etc" / "nginx" / "sites-enabled").mkdir(parents=True)
    (tmp_path / "etc" / "nginx" / "sites-available").mkdir(parents=True)
    (tmp_path / "etc" / "nginx" / "nginx.conf").write_text("http { include sites-enabled/*; }\n")
    for folder in ("etc/systemd/system", "usr/local/bin", "var/lib"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "etc" / "os-release").write_text('PRETTY_NAME="Ubuntu 24.04 LTS"\n')
    make_cert(tmp_path)
    (tmp_path / "built-relay").write_bytes(b"#!/bin/sh\n")
    return FakeVps(layout=paths.Layout(tmp_path))


@pytest.fixture
def docker_vps(vps: FakeVps) -> FakeVps:
    vps.programs.add("docker")
    vps.layout.at(DOCKER).parent.mkdir(parents=True, exist_ok=True)
    vps.layout.at(DOCKER).write_text("")
    vps.layout.at("/var/lib/docker/volumes").mkdir(parents=True)
    return vps


@pytest.fixture
def caddy_vps(vps: FakeVps) -> FakeVps:
    vps.programs, vps.active = {"caddy"}, {"caddy"}
    caddyfile = vps.layout.at(paths.CADDYFILE)
    caddyfile.parent.mkdir(parents=True)
    caddyfile.write_text("other.example.com {\n\trespond \"hello\"\n}\n")
    return vps


@pytest.fixture
def pem(vps: FakeVps) -> tuple[str, str]:
    return str(vps.layout.root / "origin.crt"), str(vps.layout.root / "origin.key")
