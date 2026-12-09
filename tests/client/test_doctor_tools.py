"""client/doctor_tools.py: doctor says a node lacks a tool before any job."""

from mulebox.client import doctor_tools
from mulebox.common.config import ProjectConfig


def worker(name, commands, capabilities=("linux", "unisolated"), online=True):
    return {"worker": name, "online": online, "capabilities": list(capabilities),
            "commands": commands}


def test_a_tool_no_node_has_is_said_with_whose_fix_it_is():
    project = ProjectConfig(project="example-app", jobs={"check": "go test ./..."})
    found = doctor_tools.findings(project, [worker("build-1", {"cargo": "/x/cargo"})])
    assert len(found) == 1 and found[0].level == "warn" and found[0].topic == "tools"
    assert "`go` is not found on build-1" in found[0].text
    assert "exit 127" in found[0].text and "job_path" in found[0].text
    assert "For the user" in found[0].text


def test_one_node_lacking_it_is_named_beside_the_one_that_has_it():
    project = ProjectConfig(project="example-app", jobs={"check": "go test ./..."})
    found = doctor_tools.findings(project, [worker("build-1", {}),
                                            worker("build-2", {"go": "/usr/local/go/bin/go"})])
    assert "not found on build-1; build-2 has it" in found[0].text


def test_nothing_is_said_when_the_tool_is_there_or_cannot_be_judged():
    project = ProjectConfig(project="example-app", jobs={"check": "go test ./..."})
    assert doctor_tools.findings(project, [worker("build-1", {"go": "/g/go"})]) == []
    assert doctor_tools.findings(project, [worker("build-1", None)]) == []  # an older worker
    assert doctor_tools.findings(project, [worker("build-1", {}, online=False)]) == []
    assert doctor_tools.findings(project, [worker("build-1", {}, ("linux", "isolated"))]) == []
    compose = ProjectConfig(project="example-app", jobs={"check": "go test"},
                            compose=("compose.yml",))
    assert doctor_tools.findings(compose, [worker("build-1", {})]) == []


def test_a_pinned_toolchain_gives_its_tools():
    project = ProjectConfig(project="example-app", jobs={"check": "npm test && npx tsc"},
                            toolchain={"node": "22.22.3"}, install="npm ci")
    assert doctor_tools.wanted(project) == []
    assert doctor_tools.wanted(ProjectConfig(project="a", jobs={"c": "npm test"})) == ["npm"]


def test_a_pinned_go_gives_go():
    project = ProjectConfig(project="example-app", jobs={"test": "go test ./... && gofmt -l ."},
                            toolchain={"go": "1.22.5"})
    assert doctor_tools.wanted(project) == []
