"""A compose job sent from away, walled (worker/compose_walled.py, compose_file.py; M27.8)."""

import pytest

from mulebox.common import start_note
from mulebox.common.compose import ComposeError
from mulebox.worker import compose_walled, walled


def model(**services):
    return {"name": "p", "services": services or {"api": {"image": "python:3.12"},
                                                  "db": {"image": "postgres:16",
                                                         "networks": {"back": None}}},
            "networks": {"back": {}}}


def test_every_network_is_internal_with_no_node_address_and_the_default_declared():
    m = model()
    notes = compose_walled.apply(m)
    assert set(m["networks"]) == {"back", "default"}
    for net in m["networks"].values():
        assert net["internal"] is True
        assert net["driver_opts"]["com.docker.network.bridge.inhibit_ipv4"] == "true"
    assert m["services"]["api"]["networks"] == {"default": None}
    assert "walled" in notes[0]


def test_services_use_the_proxy_and_reach_each_other_directly():
    m = model(api={"image": "x", "environment": {"HTTPS_PROXY": "http://192.168.1.50:3128",
                                                 "KEEP": "1"}},
              db={"image": "y"})
    compose_walled.apply(m)
    env = m["services"]["api"]["environment"]
    assert env["HTTPS_PROXY"] == f"http://{walled.ALIAS}:{walled.PORT}"
    assert env["NO_PROXY"] == f"{walled.NO_PROXY},api,db" and env["KEEP"] == "1"


@pytest.mark.parametrize("spec, code", [
    ({"image": "x", "build": {"context": "."}}, "remote.compose_build"),
    ({"image": "x", "network_mode": "host"}, "compose.refused"),
    ({"image": "x", "network_mode": "bridge"}, "compose.refused"),
    ({"image": "x", "network_mode": "service:not-here"}, "compose.refused"),
    ({"image": "x", "network_mode": "container:db"}, "compose.refused"),
    ({"image": "x", "pid": "service:db"}, "compose.refused"),
    ({"image": "x", "pid": "host"}, "compose.refused"),
    ({"image": "x", "extra_hosts": ["node:host-gateway"]}, "compose.refused"),
    ({"image": "x", "extra_hosts": {"node": "host-gateway"}}, "compose.refused"),
])
def test_what_leaves_the_walls_is_refused(spec, code):
    with pytest.raises(ComposeError) as refused:
        compose_walled.apply(model(api=spec))
    assert refused.value.error_code == code
    if code == "compose.refused":  # nothing to turn on, and never "doctor shows it" alone
        assert "send it at home" in start_note.lines(refused.value)


def test_every_refusal_is_told_at_once_for_doctor():
    m = model(api={"image": "x", "pid": "host"}, db={"image": "y", "network_mode": "bridge"})
    m["networks"]["back"] = {"external": True}
    said = [str(problem) for problem in compose_walled.refusals(m)]
    assert len(said) == 3 and "pid: host" in said[0] and "back is external" in said[2]


def test_an_external_network_or_another_driver_is_refused():
    for net in ({"external": True}, {"driver": "macvlan"}):
        m = model()
        m["networks"]["back"] = net
        with pytest.raises(ComposeError):
            compose_walled.apply(m)


def test_a_service_may_share_the_walls_of_another_of_the_job():
    m = model(browser={"image": "x", "network_mode": "service:db"}, db={"image": "y"})
    compose_walled.apply(m)
    browser = m["services"]["browser"]
    assert browser["network_mode"] == "service:db" and "networks" not in browser
    assert m["services"]["db"]["networks"] == {"default": None}
    assert m["networks"]["default"]["internal"] is True
    assert browser["environment"]["HTTPS_PROXY"] == f"http://{walled.ALIAS}:{walled.PORT}"
    with pytest.raises(ComposeError):  # the one it shares with is held to the same rule
        compose_walled.apply(model(browser={"image": "x", "network_mode": "service:db"},
                                   db={"image": "y", "network_mode": "host"}))


def test_a_service_with_no_network_stays_without_one():
    m = model(api={"image": "x", "network_mode": "none"})
    compose_walled.apply(m)
    assert "networks" not in m["services"]["api"]


@pytest.mark.parametrize("image, host", [
    ("postgres:16", compose_walled.HUB), ("library/redis", compose_walled.HUB),
    ("ghcr.io/example/app:1", "ghcr.io"), ("registry.lan:5000/app", "registry.lan"),
    ("localhost/app", "localhost"),
])
def test_the_registry_of_an_image(image, host):
    assert compose_walled.registry_of(image) == host


def test_a_registry_at_a_private_address_is_refused_before_any_pull():
    addresses = {compose_walled.HUB: ["3.216.34.172"], "registry.lan": ["192.168.1.50"]}
    m = model(api={"image": "postgres:16"}, db={"image": "registry.lan:5000/db"})
    with pytest.raises(ComposeError) as refused:
        compose_walled.check_registries(m, lambda host: addresses[host])
    assert refused.value.error_code == "remote.registry_private"
    assert "192.168.1.50" in str(refused.value)
    compose_walled.check_registries(model(api={"image": "postgres:16"}),
                                    lambda host: addresses[host])

    def gone(host):
        raise OSError("no such host")

    assert "does not resolve" in compose_walled.registry_problem(["x.example"], gone)


def test_a_walled_network_keeps_nothing_of_the_projects_own_address_settings():
    m = model(api={"image": "x", "networks": {"back": None}})
    m["networks"]["back"] = {"enable_ipv6": True, "labels": {"k": "v"},
                             "ipam": {"config": [{"subnet": "192.168.1.0/24"}]},
                             "driver_opts": {"com.docker.network.bridge.inhibit_ipv4": "false",
                                             "com.docker.network.bridge.name": "eth0"}}
    compose_walled.apply(m)
    back = m["networks"]["back"]
    assert back["enable_ipv6"] is False and "ipam" not in back and back["labels"] == {"k": "v"}
    assert back["driver_opts"] == {"com.docker.network.bridge.inhibit_ipv4": "true"}


def test_a_build_is_kept_only_on_a_node_that_builds_walled():
    with pytest.raises(ComposeError) as refused:
        compose_walled.apply(model(api={"image": "x", "build": {"context": "."}}))
    assert refused.value.error_code == "remote.compose_build"
    assert "mulebox setup" in start_note.lines(refused.value)  # the code's own fix, once
    m = model(api={"image": "x", "build": {"context": "."}})
    compose_walled.apply(m, builds=True)
    assert m["services"]["api"]["build"] == {"context": "."}
