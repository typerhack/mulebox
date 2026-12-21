"""`mulebox setup`'s check of the builder rule, and the rule's line (client/builder_rule.py,
common/apparmor_rule.py; M27.8)."""

import hashlib
import subprocess

from mulebox.client import builder_rule
from mulebox.common import apparmor_rule


def node(**said):
    return lambda target, script: "\n".join(f"{k}={v}" for k, v in said.items())


def test_the_line_is_said_only_where_it_is_missing():
    said = []
    sha = hashlib.sha256(apparmor_rule.TEXT.encode()).hexdigest()
    assert builder_rule.check("pc", said.append, node(restricted="1")) == "no gateway"
    assert builder_rule.check("pc", said.append, node(gateway="yes", restricted="0")) \
        == "not needed"
    assert builder_rule.check("pc", said.append, node(gateway="yes", restricted="1", sha=sha)) \
        == "installed"
    assert said == []
    assert builder_rule.check("pc", said.append, node(gateway="yes", restricted="1")) \
        == "needs the line"
    assert apparmor_rule.sudo_line() in said[0]


def test_the_line_writes_exactly_the_rules_text(tmp_path):
    shell = apparmor_rule.shell().replace(str(apparmor_rule.PATH), str(tmp_path / "rule"))
    shell = shell.replace("apparmor_parser -r", "true")
    subprocess.run(["sh", "-c", shell], check=True, capture_output=True)
    assert (tmp_path / "rule").read_text() == apparmor_rule.TEXT
    assert apparmor_rule.installed(tmp_path / "rule")


def test_restricted_reads_the_kernels_switch(tmp_path):
    switch = tmp_path / "s"
    assert not apparmor_rule.restricted(switch)
    switch.write_text("1\n")
    assert apparmor_rule.restricted(switch) and apparmor_rule.needed(switch, tmp_path / "none")
