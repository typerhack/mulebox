"""Where the gateway's upgrade lives on a node, for the dev machine's setup
(client/gateway_upgrade.py) and the node's waiter (worker/upgrade_gateway.py) alike."""

UPGRADER = "mulebox-gateway-upgrade"
SYSTEM_UPGRADER = f"/usr/local/sbin/{UPGRADER}"
SYSTEM_GATEWAY = "/usr/local/bin/mulebox-gateway"
UPGRADER_CONF = "/etc/mulebox/gateway-upgrade.conf"
STAGING = ".mulebox/upgrade"  # under the node user's home
RUN_TIMEOUT_S = 180  # the upgrader watches the service for 30 s after a restart
