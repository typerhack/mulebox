"""The worker's service: recover what a last run left, then the claim loop."""

from __future__ import annotations

import threading

from mulebox.common.config import NodeConfig
from mulebox.common.errors import MuleboxError
from mulebox.common.log import get_logger
from mulebox.common.redact import StreamRedactor, secret_values
from mulebox.runners import layout, runner_slots
from mulebox.runners.runner_slices import runner_slots_for
from mulebox.runners.sliced_services import SlicedServices
from mulebox.runners.mirror_keeper import MirrorKeeper
from mulebox.runners.place_keeper import PlaceKeeper
from mulebox.runners.runner_controls import RunnerControls, RunnerUnit
from mulebox.runners.runner_meter import CiContainers, PlaceGroups, RunnerMeter
from mulebox.runners.gh_watch import GhWatch
from mulebox.runners.supervise import Supervisor, alive_for_platform, place_container_name
from mulebox.services.base import Manager
from mulebox.services.manager import for_platform
from mulebox.worker.agent import Agent
from mulebox.worker.cert_keeper import CertKeeper
from mulebox.worker.relays_keeper import RelaysKeeper
from mulebox.worker.docker import Docker
from mulebox.worker.executor import Executor
from mulebox.worker.link import CoordinatorLink
from mulebox.worker.live_config import LiveConfig
from mulebox.worker import power_cut
from mulebox.worker.paths import NodePaths

LOG = get_logger("worker.serve")


def serve(node: NodeConfig, link: CoordinatorLink, executor: Executor, *,
          paths: NodePaths | None = None, stop: threading.Event | None = None,
          docker: Docker | None = None, services: Manager | None = None,
          live: LiveConfig | None = None) -> None:
    """Recovery first, then the claim loop until `stop` is set; `live` follows node.toml."""
    paths = paths or NodePaths.from_config(node.roots)
    stop = stop or threading.Event()
    ci = CiContainers(paths.runners, docker)
    services = services or for_platform()
    slots = runner_slots_for(executor, services, lambda: agent.node)
    if slots is not None:  # GitHub runs in slots of their own (M16.14 step 5)
        services = SlicedServices(services, slots, paths)
    steer = RunnerControls(RunnerUnit(services), docker or Docker(), ci.of,
                           place=lambda runner: place_container_name(paths.runners / runner),
                           slot=lambda runner: runner_slots.round_slot(paths.runners / runner),
                           slots=slots)
    agent = Agent(node, link, executor, paths, docker=docker,
                  supervisor=None if node.relay else Supervisor(node.name, paths.runners, alive=alive_for_platform(),
                                        redactor=lambda: StreamRedactor(
                                            secret_values(node.job_env)),
                                        meter=RunnerMeter.for_platform(
                                            ci, services,
                                            places=PlaceGroups(paths.runners, docker),
                                            slots=lambda runner: runner_slots.group_of(
                                                paths, runner)),
                                        controls=steer), live=live)
    power_cut.after_start(paths, power_cut.current_boot())  # before recovery cleans up
    try:  # an upgrade reaches the runners' next job
        for runner in layout.refresh_hooks(paths, lambda name, exc: LOG.warning(
                "runner %s: could not bring its hook scripts up to this version: %s", name, exc)):
            LOG.info("runner %s: hook scripts brought up to this version", runner)
    except (MuleboxError, OSError) as exc:  # the runners' folder itself
        LOG.warning("could not bring the runners' hook scripts up to this version: %s", exc)
    agent.recover()
    agent.check_now(agent.clock())  # its own health, before it claims (agent_health.py)
    places = PlaceKeeper(node.name, link, paths,  # isolated runners: a container per CI job
                         mirrors=MirrorKeeper(paths),  # and their checkout copies (M23.14)
                         slots=slots)
    tend = getattr(services, "tend", None)  # listening runners in their layout (M16.14)
    github = GhWatch(node.name, link, paths, services)  # GitHub's queue for jit and once runners (M16.12)
    far = [CertKeeper(link), RelaysKeeper(link)] if node.relay else []  # in another place (M27.11)
    LOG.info("worker %s ready (%d slot(s))", node.name, node.slots)
    while not stop.is_set():
        try:
            agent.step()
            for keeper in far:
                keeper.tick(agent.clock())
            if not far:  # GitHub's runners are for nodes at home
                places.sync()
                github.sync()
            if tend is not None:
                tend()
        except (MuleboxError, OSError) as exc:
            LOG.error("worker step failed: %s", exc)
        stop.wait(agent.wait_s())
    places.shutdown()
    agent.shutdown()
    power_cut.stopped(paths)
