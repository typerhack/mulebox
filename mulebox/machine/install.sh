#!/usr/bin/env bash
# Install or upgrade mulebox on a node (Linux with systemd, or macOS), for the current user.
#
#   bash install.sh /path/to/mulebox-<version>-py3-none-any.whl
#
# Safe to rerun: an upgrade installs the new wheel and restarts the services.
# Each install builds a venv of its own under ~/.mulebox/venvs and swaps it in with one rename of
# the ~/.mulebox/venv link, so a power cut at any moment leaves a whole mulebox (docs/design.md,
# Sudden power loss). Never uses sudo. The one directory it deletes is an old venv of its own,
# past the one in use and the one before it; otherwise only exact, known temp files are removed. node.toml.example must sit
# and venv.sh must sit next to this script (`mulebox setup` sends them, and requirements.lock). The services (systemd units or launchd agents)
# are mulebox's own: `mulebox service install` writes and starts them (mulebox/services/).
# venv.sh, beside this file, holds the venv steps.
# Runs on the bash a Mac has (3.2), so nothing newer than that is used.
# Environment: MULEBOX_PYTHON picks the Python to use (default python3). MULEBOX_COORDINATOR
# (an ssh target) and MULEBOX_COORDINATOR_KEY (an absolute key path) make a new node.toml a
# worker of that coordinator, with no coordinator or dashboard of its own (`setup --worker-of`).
# MULEBOX_RELAY=1 makes it a worker that reaches its coordinator through the relay instead
# (`remote add-node`); MULEBOX_NODE_NAME names it in place of its host name.
# MULEBOX_DEV=1 starts a new node.toml in dev mode (`setup --dev`).
set -euo pipefail

MB_HOME="$HOME/.mulebox"
MB_TMP="$MB_HOME/tmp"
TRIAL_S="${MULEBOX_TRIAL_S:-60}"  # how long an upgrade is on trial (services/trial.py)
BIN="$MB_HOME/bin/mulebox"
CONFIG_DIR="$HOME/.config/mulebox"
NODE_TOML="$CONFIG_DIR/node.toml"
PYTHON="${MULEBOX_PYTHON:-python3}"
HERE="${BASH_SOURCE[0]}"  # this file's folder, with no outside tool (tests run with a bare PATH)
case "$HERE" in */*) HERE="${HERE%/*}" ;; *) HERE=. ;; esac
SCRIPT_DIR="$(cd "$HERE" && pwd)"
# shellcheck source=SCRIPTDIR/venv.sh
source "$SCRIPT_DIR/venv.sh"

say() { printf '%s\n' "$*"; }
die() { printf 'mulebox install: error: %s\n' "$*" >&2; exit 1; }

# --- checks ------------------------------------------------------------------------

OS="$(uname -s)"

check_platform() {
    case "$OS" in
        Linux)
            command -v systemctl >/dev/null 2>&1 || die "systemd is required (systemctl not found)"
            systemctl --user show-environment >/dev/null 2>&1 \
                || die "'systemctl --user' does not work; log in through ssh or a desktop session, not su"
            git --version >/dev/null 2>&1 \
                || die "git is required, as jobs run from a project's repository here; on Ubuntu or Debian: sudo apt-get install git"
            ;;
        Darwin)
            # An ssh login reads no shell profile, so Homebrew's folders are not on PATH yet.
            PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
            export PATH
            # /usr/bin/git is there even without git: it only offers to install the tools.
            git --version >/dev/null 2>&1 \
                || die "git is required, as jobs run from a project's repository here; on the Mac: xcode-select --install"
            ;;
        *) die "nodes run Linux or macOS (found $OS)" ;;
    esac
}

new_enough() {  # is $1 a Python 3.12 or newer?
    command -v "$1" >/dev/null 2>&1 \
        && "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null
}

# With no MULEBOX_PYTHON, python3 if it is new enough, else the newest python3.N found: Homebrew's
# python@3.13 installs `python3.13` only, and a Mac's own `python3` is older.
pick_python() {
    local name
    [ -z "${MULEBOX_PYTHON:-}" ] || return 0
    new_enough "$PYTHON" && return 0
    for name in python3.14 python3.13 python3.12; do
        if new_enough "$name"; then
            PYTHON="$name"
            return 0
        fi
    done
    return 0
}

check_python() {
    local how="install Python 3.12 or newer"
    [ "$OS" = "Darwin" ] && how="$how, such as with Homebrew: brew install python@3.13"
    pick_python
    command -v "$PYTHON" >/dev/null 2>&1 || die "$PYTHON not found; $how"
    "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
        || die "Python 3.12 or newer is required ($PYTHON is $("$PYTHON" -V 2>&1)); $how"
}

python_minor() {  # major.minor of $PYTHON, e.g. 3.12
    "$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])'
}

check_wheel() {
    [ -f "$1" ] || die "wheel not found: $1"
    case "$1" in *.whl) ;; *) die "not a wheel file: $1" ;; esac
}

# The same `mulebox` name on a node as on the dev machine. A real file of that name is
# someone else's, so it stays.
link_on_path() {
    local link="$HOME/.local/bin/mulebox"
    mkdir -p "$HOME/.local/bin"
    if [ -e "$link" ] && [ ! -L "$link" ]; then
        say "mulebox install: note: $link is a real file, left alone"
        return 0
    fi
    ln -sfn "$BIN" "$link"
}

# --- node config and roots -----------------------------------------------------------

node_name() {  # short hostname, reduced to the characters a node name may use
    local raw
    raw="$(hostname -s 2>/dev/null || hostname)"
    raw="$(printf '%s' "$raw" | tr -c 'A-Za-z0-9._-' '-')"
    raw="${raw#"${raw%%[A-Za-z0-9]*}"}"
    printf '%s\n' "${raw:-mulebox-node}"
}

render_node_config() {  # template name home -> TOML on stdout
    local text
    # bash >= 5.2 would expand '&' in the replacement; turn that off (no-op on older bash).
    shopt -u patsub_replacement 2>/dev/null || true
    text="$(<"$1")"
    text="${text//@NAME@/$2}"
    text="${text//@HOME@/$3}"
    if [ -n "${MULEBOX_COORDINATOR:-}" ]; then
        case "$MULEBOX_COORDINATOR${MULEBOX_COORDINATOR_KEY:-}" in
            *\"*|*\\*) die "the coordinator address or key path holds a quote or backslash" ;;
        esac
        local worker
        worker="roles = [\"worker\"]"$'\n'"coordinator = \"$MULEBOX_COORDINATOR\""
        [ -n "${MULEBOX_COORDINATOR_KEY:-}" ] && \
            worker+=$'\n'"coordinator_key = \"$MULEBOX_COORDINATOR_KEY\""
        text="${text//roles = \[\"coordinator\", \"worker\"\]/$worker}"
        text="${text//mode = \"local\"/mode = \"off\"}"
    fi
    if [ "${MULEBOX_RELAY:-}" = 1 ]; then
        local far
        far="roles = [\"worker\"]"$'\n'"relay = true"
        text="${text//roles = \[\"coordinator\", \"worker\"\]/$far}"
        text="${text//mode = \"local\"/mode = \"off\"}"
    fi
    if [ "${MULEBOX_DEV:-}" = 1 ]; then
        text="${text//# dev = false/dev = true}"
    fi
    printf '%s\n' "$text"
}

# `mulebox off` (common/off_mark.py) lasts until its owner says `mulebox on`: an install ends with
# the services started, so it is refused before it changes anything.
refuse_when_off() {
    [ ! -e "$MB_HOME/off.json" ] || die "mulebox is off on this machine, and an install would turn \
it on; run \`mulebox on\` here first (\`mulebox status\` says since when and by whom), then upgrade"
}

write_node_config() {
    mkdir -p "$CONFIG_DIR"
    if [ -e "$NODE_TOML" ]; then
        say "Keeping existing $NODE_TOML."
        return 0
    fi
    local draft="$NODE_TOML.new.$$"
    render_node_config "$SCRIPT_DIR/node.toml.example" "${MULEBOX_NODE_NAME:-$(node_name)}" "$HOME" > "$draft"
    if ! node_info "$draft" >/dev/null; then
        rm -f "$draft"
        die "the generated node config did not validate (see above)"
    fi
    mv "$draft" "$NODE_TOML"
    say "Wrote $NODE_TOML (edit it to change roots, slots or capabilities)."
}

# Validate a node.toml with mulebox itself; print a "root <path>" line per root.
node_info() {
    "$VENV/bin/python" - "$1" <<'PY'
import sys
from pathlib import Path
from mulebox.common.config import ConfigError, load_node_config
try:
    node = load_node_config(Path(sys.argv[1]))
except ConfigError as exc:
    sys.exit(f"mulebox install: error: {exc}")
for path in node.roots.values():
    print("root", path)
PY
}

check_roots() {  # the roots must pass mulebox's own safety checks once they exist
    "$VENV/bin/python" - "$NODE_TOML" <<'PY'
import sys
from pathlib import Path
from mulebox.common.config import load_node_config
from mulebox.common.errors import MuleboxError
from mulebox.common.roots import Roots
try:
    Roots.from_config(load_node_config(Path(sys.argv[1])).roots)
except MuleboxError as exc:
    sys.exit(f"mulebox install: error: unsafe roots in {sys.argv[1]}: {exc}")
PY
}

ROOTS=()
read_node_config() {  # the roles are read by `mulebox service install` itself
    local kind rest info
    info="$(node_info "$NODE_TOML")" || die "fix $NODE_TOML and run the installer again"
    ROOTS=()
    while read -r kind rest; do
        [ "$kind" = "root" ] && ROOTS+=("$rest")
    done <<<"$info"
    return 0
}

make_roots() {
    local root
    for root in "${ROOTS[@]}"; do
        mkdir -p "$root"
        chmod 750 "$root"
    done
    check_roots
}

# --- services --------------------------------------------------------------------------

# Where each step of an upgrade starts and ends, for the node's waiter (worker/upgrade_steps.py);
# only when it asks, so a plain `mulebox setup` prints none of these.
step() {  # name, start|end
    [ -n "${MULEBOX_STEPS:-}" ] && say "mulebox step: $1 $2"
    return 0
}

install_services() {  # systemd units or launchd agents, by mulebox itself (mulebox/services/)
    "$BIN" service install --config "$NODE_TOML" || die "the services did not start (see above)"
}

# An upgrade on trial (services/trial.py): the services must hold for TRIAL_S seconds and a worker
# reach its coordinator, or the version before comes back. A first install has none to go back to.
trial_services() {  # since: when the services were restarted
    [ -n "$PREVIOUS_VENV" ] || return 0
    "$BIN" service trial --config "$NODE_TOML" --since "$1" --seconds "$TRIAL_S" \
        || die "the new version did not hold (see above)"
}

# The store kept for the trial when the version before could not read it once migrated
# (services/store_copy.py), always by this install's own mulebox: the version before need not know.
keep_store() {
    [ -n "$PREVIOUS_VENV" ] || return 0
    "$BIN" service store-copy save --config "$NODE_TOML" \
        || die "the store could not be kept for the trial (see above)"
}

drop_store() {
    "$BIN" service store-copy drop --config "$NODE_TOML" >/dev/null 2>&1 || true
}

undo_on_failure() {  # the EXIT trap: a failure while the new venv is in use undoes the upgrade
    local code=$?
    if [ "$code" -ne 0 ] && [ -n "$SWAPPED" ]; then
        if roll_back; then
            say "mulebox install: the upgrade was undone; the version before runs again" >&2
        fi
    fi
    exit "$code"
}

summary() {
    say ""
    say "mulebox installed: $("$BIN" --version)"
    say "  command:  $BIN"
    say "  venv:     $VENV"
    say "  config:   $NODE_TOML"
    say "  roots:    ${ROOTS[*]}"
}

main() {
    [ $# -eq 1 ] || { say "usage: bash install.sh <mulebox wheel>" >&2; exit 2; }
    local wheel
    check_wheel "$1"
    wheel="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
    check_platform
    check_python
    refuse_when_off
    trap undo_on_failure EXIT
    step install start
    [ -d "$MB_HOME" ] || mkdir -m 750 "$MB_HOME"
    mkdir -p "$MB_TMP"
    new_venv
    install_wheel "$wheel" "$SCRIPT_DIR/requirements.lock"
    swap_venv
    prune_venvs
    write_node_config
    read_node_config
    make_roots
    summary
    step install end
    local since
    since="$(date +%s)"
    step restart start
    keep_store
    install_services
    step restart end
    if [ -n "$PREVIOUS_VENV" ]; then
        step trial start
        trial_services "$since"
        step trial end
    fi
    SWAPPED=""
    drop_store
}

# Run main unless sourced (the tests source this file to call single functions).
if ! (return 0 2>/dev/null); then
    main "$@"
fi
