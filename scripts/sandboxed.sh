#!/usr/bin/env bash
# Run a rolecrawl command in a throwaway home, with no network and no AI, and list what it wrote.
#
#   scripts/sandboxed.sh calibrate
#   scripts/sandboxed.sh run --dry-run --no-review --from <listings.json>
#
# The home is a new temporary folder holding a copy of tests/config.toml (the fictional user), so
# nothing reads or writes your own settings, data or vault. The command runs in its own network
# namespace (unshare -rn), where nothing outside can be reached. ROLECRAWL_NO_AI refuses every call to an
# AI, and a stand-in `claude` that always fails comes first on PATH. The verifier subagent (.claude/agents/verifier.md) uses this.
#
# It is stopped after SANDBOX_SECONDS (300 by default); exit code 124 means it ran out of time.
# A run never waits for the network here (network_problem in run.py). The sandbox has only a loopback
# interface, so `run --no-review` stops at once: "No network: boards-api.greenhouse.io gave no answer".
# Without --no-review it stops first on the missing evidence file, as the sandbox has none. Saved
# listings skip the network check: scripts/sandboxed.sh run --dry-run --no-review --from <listings.json>.
#
# It lists what the command wrote in the throwaway home, and what changed in the project folder,
# from git status before and after, ignored files included. A further change to a file that was
# already changed before the command ran doesn't show there.
#
# It needs a git clone, not a downloaded release, to list what changed in the project folder.
# Linux only: it needs unshare from util-linux and unprivileged user namespaces. Where those are
# missing it stops before running anything, rather than run with the network on.
set -euo pipefail

if ! command -v unshare >/dev/null 2>&1 || ! unshare -rn true 2>/dev/null; then
    echo "unshare -rn isn't available here, so the command can't be cut off from the network. Nothing was run." >&2
    exit 2
fi

root=$(cd "$(dirname "$0")/.." && pwd)
if ! git -C "$root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "$root is not a git clone, which this script needs to list what changed there. Nothing was run." >&2
    exit 2
fi
home=$(mktemp -d "${TMPDIR:-/tmp}/rolecrawl-sandbox.XXXXXX")
mkdir -p "$home/bin" "$home/.config/rolecrawl" "$home/.local/share" "$home/.local/state" "$home/.cache"
cp "$root/tests/config.toml" "$home/.config/rolecrawl/config.toml"
printf '#!/bin/sh\necho "claude is switched off in this sandbox" >&2\nexit 1\n' >"$home/bin/claude"
chmod +x "$home/bin/claude"
touch "$home/.started"

# Every path git sees in the project folder, tracked or not, ignored or not, with its state.
project_state() {
    git -C "$root" status --porcelain --untracked-files=all --ignored=traditional 2>/dev/null | sort
}
before=$(project_state)

status=0
env -i \
    HOME="$home" \
    PATH="$home/bin:$PATH" \
    LANG=C.UTF-8 \
    TERM=dumb \
    XDG_CONFIG_HOME="$home/.config" \
    XDG_DATA_HOME="$home/.local/share" \
    XDG_STATE_HOME="$home/.local/state" \
    XDG_CACHE_HOME="$home/.cache" \
    ROLECRAWL_NO_ALERTS=1 \
    ROLECRAWL_NO_AI=1 \
    ROLECRAWL_HEADLESS=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    timeout "${SANDBOX_SECONDS:-300}" unshare -rn "$root/rolecrawl" "$@" || status=$?

echo
echo "Exit code: $status"
echo "Sandbox: $home"
echo "Files written:"
find "$home" -type f -newer "$home/.started" ! -path "$home/bin/*" | sed "s|^$home/|  ~/|" | sort
echo "Changed in the project folder:"
comm -13 <(printf '%s\n' "$before") <(project_state) | sed 's|^|  |'
exit "$status"
