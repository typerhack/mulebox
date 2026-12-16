"""A retired project's cleanup on a node (worker/retire.py, orders.py; M33.4)."""

import time
from types import SimpleNamespace

from mulebox.common.protocol import Message, MessageType
from mulebox.worker import orders, retire

from .test_orders import Node, tree


class Asked:
    """The coordinator's answers to `retire` `current`, one per question, then the last."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def call(self, msg):
        self.asked.append(msg.body)
        current = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return Message(MessageType.RETIRE_OK, msg.request_id,
                       {"current": current, "features": ["retire"]})


class Retiring(Node):
    def __init__(self, node, paths, *answers):
        super().__init__(node, paths)
        self.link = Asked(*answers)


def settle(agent, now):
    """Wait for the orders' threads, then report what ended."""
    deadline = time.time() + 5
    while agent._order_state()["running"] and time.time() < deadline:
        time.sleep(0.01)
    agent._ordering(now)


def test_its_folder_caches_and_job_folders_go_and_the_rest_stays(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    tree(paths, tmp_path, "feature/x")
    cache = paths.package_cache("example-app", "npm")
    cache.mkdir(parents=True)
    (cache / "pkg.tgz").write_bytes(b"x" * 100)
    other = paths.package_cache("example-api", "npm")
    other.mkdir(parents=True)
    shared = paths.toolchains_dir() / "node"
    shared.mkdir(parents=True)
    (paths.project_dir("example-app") / "leftover").mkdir(parents=True)
    said = []
    code, freed = retire.run(node, paths, "example-app", set(), said.append)
    assert code == 0 and freed > 100
    assert not paths.project_home("example-app").exists()  # the newest branch too
    assert not paths.packages_dir("example-app").exists()
    assert not paths.project_dir("example-app").exists()
    assert other.is_dir() and shared.is_dir()
    assert "images stay" in said[-1]


def test_a_job_of_it_on_the_node_keeps_everything(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    said = []
    assert retire.run(node, paths, "example-app", {"example-app"}, said.append) == (
        retire.SKIPPED, 0)
    assert paths.project_home("example-app").is_dir() and "stay" in said[0]


def test_the_order_answers_with_what_it_freed_and_rechecks_the_node(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    agent = Retiring(node, paths, True)
    agent.active = {"j1": SimpleNamespace(project="example-app", folder_name="main")}
    agent._take_orders({"orders": [{"order_id": "ord-1", "action": "retire",
                                    "project": "example-app", "generation": 1}]})
    settle(agent, 1.0)
    sent = agent.sent[0]
    assert sent.type is MessageType.ORDER_DONE and sent.body["exit_code"] == retire.SKIPPED
    assert paths.project_home("example-app").is_dir()
    agent.active = {}
    agent._take_orders({"orders": [{"order_id": "ord-2", "action": "retire",
                                    "project": "example-app", "generation": 1}]})
    settle(agent, 2.0)
    done = agent.sent[1].body
    assert done["exit_code"] == 0 and done["freed"] > 0
    assert not paths.project_home("example-app").exists()


def test_an_order_from_before_has_no_freed(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    code, output, extra = orders.retired({"project": "Bad/Name"}, node, paths, set())
    assert code == 2 and extra == {} and "not a safe folder name" in output


def test_it_asks_before_each_removal_and_stops_once_the_project_is_back(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    cache = paths.package_cache("example-app", "npm")
    cache.mkdir(parents=True)
    (cache / "pkg.tgz").write_bytes(b"x" * 100)
    agent = Retiring(node, paths, True, False)  # brought back after the first removal
    agent._take_orders({"orders": [{"order_id": "ord-1", "action": "retire",
                                    "project": "example-app", "generation": 7}]})
    settle(agent, 1.0)
    assert agent.sent[0].body["exit_code"] == retire.SKIPPED
    assert not paths.project_home("example-app").exists()
    assert cache.is_dir()  # asked again before its caches: the project is back, they stay
    assert [a["generation"] for a in agent.link.asked] == [7, 7]
    assert agent.link.asked[0]["action"] == "current"
    assert agent.link.asked[0]["worker"] == node.name


def test_a_job_of_the_same_name_in_another_case_keeps_everything(node, paths, tmp_path):
    tree(paths, tmp_path, "main")
    assert retire.run(node, paths, "example-app", {"Example-App"}, lambda line: None)[0] == (
        retire.SKIPPED)
