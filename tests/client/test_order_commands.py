"""`mulebox queue rules` and `mulebox project priority` through the real coordinator code."""

import json

from mulebox import cli

from .test_detached import detach


def test_rules_show_set_and_reset(local, capsys):
    assert cli.main(["queue", "rules"]) == 0
    out = capsys.readouterr().out
    assert "first come, first served" in out and "fair turns between projects: off" in out
    assert cli.main(["queue", "rules", "--branch", "main=high", "--fair-turns", "on",
                     "--project", "example-app=-2", "--aging", "15",
                     "--workflow", "Nightly build=low"]) == 0
    out = capsys.readouterr().out
    assert "workflows      Nightly build -1" in out
    assert "projects       example-app -2" in out and "branches       main +1" in out
    assert "+1 every 15 min in line" in out and "fair turns between projects: on" in out
    assert cli.main(["queue", "rules", "--json"]) == 0
    rules = json.loads(capsys.readouterr().out)["rules"]
    assert rules["branches"] == {"main": 1} and rules["fair_turns"] is True
    assert cli.main(["queue", "rules", "--reset"]) == 0
    assert "first come, first served" in capsys.readouterr().out


def test_a_bad_level_or_option_says_why(local, capsys):
    assert cli.main(["queue", "rules", "--github", "loud"]) == 4
    assert "github must be low, normal, high" in capsys.readouterr().err
    assert cli.main(["queue", "rules", "--project", "example-app"]) == 2
    assert "NAME=LEVEL" in capsys.readouterr().err
    assert cli.main(["queue", "rules", "--reset", "--aging", "5"]) == 2


def test_project_priority_and_the_reason_in_queue_and_status(local, in_project, capsys):
    job_id, _ = detach(capsys)
    assert cli.main(["project", "priority", "example-app"]) == 0
    assert capsys.readouterr().out.startswith("example-app\tlevel 0 (normal)")
    assert cli.main(["project", "priority", "example-app", "high"]) == 0
    assert capsys.readouterr().out.startswith("example-app\tlevel +1")
    assert cli.main(["status", job_id]) == 0
    assert "place: project example-app +1; then by arrival" in capsys.readouterr().out
    assert cli.main(["queue"]) == 0
    assert "place:" not in capsys.readouterr().out  # `status` has it; a pipe gets what matters
    assert cli.main(["queue", "--full"]) == 0
    assert "  place: project example-app +1; then by arrival" in capsys.readouterr().out


def test_the_order_mode_and_the_quick_lane(local, capsys):
    assert cli.main(["queue", "rules"]) == 0
    assert "Order mode: Arrival: first come, first served" in capsys.readouterr().out
    assert cli.main(["queue", "rules", "--mode", "quick", "--quick-limit", "45"]) == 0
    out = capsys.readouterr().out
    assert "Order mode: Quick jobs first" in out
    assert "2b. quick lane: on" in out and "under 45s" in out
    assert "quick place beside full slots: on" in out
    assert cli.main(["queue", "rules", "--quick-place", "off", "--json"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["rules"]["mode"] == "quick" and body["rules"]["quick_place"] is False
    assert body["in_force"]["quick_lane"] is True
    assert cli.main(["queue", "rules", "--mode", "custom", "--quick-lane", "on",
                     "--shortest-first", "on"]) == 0
    out = capsys.readouterr().out
    assert "Order mode: Custom" in out and "shortest first: on" in out
    assert cli.main(["queue", "rules", "--mode", "arrival"]) == 0
    out = capsys.readouterr().out
    assert "shortest first: off" in out and "2b. quick lane: off" in out


def test_a_mode_is_not_sent_to_a_coordinator_that_does_not_announce_it(local, capsys,
                                                                     monkeypatch):
    from mulebox.client import order_commands
    sent = []

    def older(body):
        sent.append(body)
        return {"rules": {}}  # no `modes`: an older coordinator
    monkeypatch.setattr(order_commands, "_send", older)
    assert cli.main(["queue", "rules", "--mode", "quick"]) == 2
    assert "older than the order modes" in capsys.readouterr().err
    assert sent == [{"action": "get"}]


def test_a_change_takes_the_users_code_from_stdin(monkeypatch, capsys):
    import io

    from mulebox.client import order_commands, owner_code

    sent = []

    class Remote:
        def call(self, msg):
            if msg.body.get("action") != "get":
                sent.append(msg.body)
            return type("Reply", (), {"body": {"rules": {"projects": {"example-app": 1}},
                                               "features": features}})()

    features = ["steer-rules"]

    monkeypatch.setattr(order_commands, "connect", lambda: Remote())
    monkeypatch.setattr(owner_code.sys, "stdin", io.StringIO("135790\n"))
    assert cli.main(["project", "priority", "example-app", "1", "--code", "-"]) == 0
    assert sent[-1]["code"] == "135790" and sent[-1]["action"] == "set"
    features.clear()  # an older node: said before the change, which goes with no code
    monkeypatch.setattr(owner_code.sys, "stdin", io.StringIO("135790\n"))
    assert cli.main(["project", "priority", "example-app", "2", "--code", "-"]) == 0
    assert "code" not in sent[-1] and "older than the rules" in capsys.readouterr().err
