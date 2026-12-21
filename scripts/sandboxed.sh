#!/usr/bin/env bash
# Run a rolecrawl command in a throwaway home, with no network and no Claude, and list what it wrote.
#
#   scripts/sandboxed.sh calibrate
#   scripts/sandboxed.sh run --dry-run --no-review
#
# The home is a new temporary folder holding a copy of tests/config.toml (the fictional user), so
# nothing reads or writes your own settings, data or vault. The command runs in its own network
# namespace (unshare -rn), where nothing outside can be reached, and a stand-in `claude` that always
# fails comes first on PATH. The verifier subagent (.claude/agents/verifier.md) uses this.
#
# It is stopped after SANDBOX_SECONDS (300 by default); exit code 124 means it ran out of time.
#
# Linux only: it needs unshare from util-linux and unprivileged user namespaces. Where those are
# missing it stops before running anything, rather than run with the network on.
set -euo pipefail

if ! command -v unshare >/dev/null 2>&1 || ! unshare -rn true 2>/dev/null; then
    echo "unshare -rn isn't available here, so the command can't be cut off from the network. Nothing was run." >&2
    exit 2
fi

root=$(cd "$(dirname "$0")/.." && pwd)
home=$(mktemp -d "${TMPDIR:-/tmp}/rolecrawl-sandbox.XXXXXX")
mkdir -p "$home/bin" "$home/.config/rolecrawl" "$home/.local/share" "$home/.local/state" "$home/.cache"
cp "$root/tests/config.toml" "$home/.config/rolecrawl/config.toml"
printf '#!/bin/sh\necho "claude is switched off in this sandbox" >&2\nexit 1\n' >"$home/bin/claude"
chmod +x "$home/bin/claude"
touch "$home/.started"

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
    ROLECRAWL_HEADLESS=1 \
    timeout "${SANDBOX_SECONDS:-300}" unshare -rn "$root/rolecrawl" "$@" || status=$?

echo
echo "Exit code: $status"
echo "Sandbox: $home"
echo "Files written:"
find "$home" -type f -newer "$home/.started" ! -path "$home/bin/*" | sed "s|^$home/|  ~/|" | sort
exit "$status"
