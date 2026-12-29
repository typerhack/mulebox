"""Several relays from end to end with the real programs (M36.4): two relays, one gateway and one link. The
owner adds the second at the node's terminal and gives it to the dev machine as its backup; with the first one
stopped the node stays reachable by the other, and each request reaches the coordinator once."""

import json
import subprocess

from mulebox.client import relay_sync
from mulebox.common import relay_files
from mulebox.common.config import load_client_config
from mulebox.common.protocol import encode

from .helpers import request, submit_body
from .test_remote_gateway_e2e import (  # noqa: F401  (home is a fixture; pytestmark skips without the programs)
    GATEWAY, RELAY, ask, first, free_port, home, link, pytestmark, totp, until,
)


def fresh_code(home) -> str:  # noqa: F811
    """A right code now: this step's was taken at pairing, and a test does not wait for the next."""
    path = home["gw"] / "two_factor.json"
    kept = json.loads(path.read_text())
    path.write_text(json.dumps({**kept, "last_step": None}))
    return totp(home["secret"])


def rows() -> dict[str, dict]:
    return {row["name"]: row for row in ask({"command": "away_status"})[1]["relays"]}


def second_relay(home) -> str:  # noqa: F811
    """Another relay with a home token of its own, added by name; its id."""
    state, port = home["short"] / "studio", free_port()
    state.mkdir(mode=0o700)
    token = subprocess.run([RELAY, "--state", state, "home", "add", "home-b"], capture_output=True,
                           check=True, text=True).stdout.strip()
    config = home["short"] / "studio.json"
    config.write_text(json.dumps({"listen": f"127.0.0.1:{port}", "state": str(state)}))
    home["procs"].append(subprocess.Popen([RELAY, "serve", "--config", config], stderr=subprocess.DEVNULL))
    subprocess.run([GATEWAY, "--store", home["gw"], "relay", "add", "--name", "studio", "--url",
                    f"ws://127.0.0.1:{port}"], input=token + "\n", text=True, check=True, capture_output=True)
    until(lambda: (rows()["studio"].get("service") or {}).get("connected"), "the line to the second relay", 20)
    return rows()["studio"]["id"]


def test_one_relay_stops_and_the_backup_takes_over(home, tmp_path):  # noqa: F811
    studio, folder = second_relay(home), tmp_path / ".mulebox" / "remote"
    queue = encode(request("queue"))
    code, refused = ask({"command": "device_relays", "name": "alice-laptop", "set": ["first", studio]})
    assert code and refused["error"] == "remote.code_needed"  # its lock is open
    code, said = ask({"command": "device_relays", "name": "alice-laptop", "set": ["first", studio],
                      "code": fresh_code(home)})
    assert code == 0, said
    assert relay_sync.at_home(load_client_config(), folder)
    assert [row["name"] for row in relay_files.held(folder)][1] == "studio"
    done = link("rpc", data=queue)
    assert done.returncode == 0, done.stderr
    assert relay_files.used(folder)["id"] == "first"

    home["procs"][0].kill()  # the first relay, while a session is held through it
    home["procs"][0].wait(10)
    # The gateway tells a relay of a new token within a second or so; a queue asked twice does no harm.
    until(lambda: link("rpc", data=queue, timeout=60).returncode == 0, "the backup to take over", 20)
    done = link("rpc", data=encode(request("submit", **submit_body())), timeout=60)
    assert done.returncode == 0, done.stderr
    assert relay_files.used(folder)["id"] == studio
    with home["store"].read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
    assert first(done)["body"]["job_id"]
    until(lambda: not (rows()[next(iter(rows()))].get("service") or {}).get("connected"), "the first line's end")
    assert rows()["studio"]["service"]["connected"]
    assert ask({"command": "away_off", "relay": studio})[0] == 0  # no code, and that relay alone
    assert rows()["studio"]["away"] is False
    assert next(row for row in rows().values() if row["id"] == "first")["away"] is True
    until(lambda: link("rpc", data=queue, timeout=60).returncode != 0, "the device to be cut off", 20)
