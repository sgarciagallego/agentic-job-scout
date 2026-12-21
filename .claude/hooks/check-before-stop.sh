#!/usr/bin/env bash
# Claude Code Stop hook: before Claude says it's finished, run the project's checks on uncommitted
# work. AGENTS.md asks for this, but an instruction holds most of the time, not every time.
#
# Silent when there's nothing to check (no pre-commit, or no uncommitted changes) and when the checks
# pass. When they fail, it blocks the stop and hands Claude the output to fix. If Claude is already
# continuing because of this hook, it reports the failure to the user instead of blocking again, so
# it can never loop.

set -u
# Started by the pipeline itself (llm.py sets this on every claude -p): never run the checks there.
# The checks run the tests, and a test that reached Claude would start more runs, each firing this
# hook again. stop_hook_active below only stops one session looping on itself, not that.
# JOB_SCOUT_HEADLESS is the name before version 3, in case a run from an older copy is still going.
[ -n "${ROLECRAWL_HEADLESS:-}${JOB_SCOUT_HEADLESS:-}" ] && exit 0
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

input=$(cat)
command -v pre-commit >/dev/null 2>&1 || exit 0
[ -n "$(git status --porcelain 2>/dev/null)" ] || exit 0

# Time-limited on every path. The limit stays under the hook's own timeout in .claude/settings.json
# (300), so a slow run is reported here rather than cut off by Claude Code; a test checks the two agree.
limit=280
if command -v timeout >/dev/null 2>&1; then
    limited=(timeout "$limit")
else
    # GNU timeout is missing on some systems, such as macOS without coreutils: Python does the same.
    limited=(python3 -c '
import subprocess, sys
try:
    sys.exit(subprocess.run(sys.argv[2:], timeout=int(sys.argv[1]), check=False).returncode)
except subprocess.TimeoutExpired:
    sys.exit(f"The checks took over {sys.argv[1]} seconds and were stopped.")
' "$limit")
fi

# Capped, so if anything ever spawns out of control only this scope is killed, not the desktop.
# 300 tasks, not fewer: the browser test alone reaches about 160 on a 16-core machine, and at a cap
# of 150 Chromium hung until its two-minute limit instead of printing.
# Whether a scope can be started is tried directly: systemctl --user is-system-running exits non-zero
# whenever any user unit has failed ("degraded"), though scopes still work then.
# Without a usable user manager, the checks run uncapped, but still time-limited.
if command -v systemd-run >/dev/null 2>&1 && systemd-run --user --scope -q true >/dev/null 2>&1; then
    checks=(systemd-run --user --scope -q -p MemoryMax=3G -p TasksMax=300 "${limited[@]}" pre-commit run --all-files)
else
    checks=("${limited[@]}" pre-commit run --all-files)
fi
output=$("${checks[@]}" 2>&1) && exit 0

# Only the hooks that failed, and what they said, to keep the message short.
failed=$(printf '%s\n' "$output" | grep -v -E '\.(Passed|Skipped)$' | tail -n 60)

INPUT="$input" FAILED="$failed" python3 - <<'PY'
import json, os

again = json.loads(os.environ["INPUT"] or "{}").get("stop_hook_active", False)
report = "pre-commit run --all-files failed:\n\n" + os.environ["FAILED"]
if again:
    print(json.dumps({"systemMessage": report + "\n\nThe checks still fail after a retry; Claude stopped anyway."}))
else:
    print(json.dumps({"decision": "block", "reason": report + "\n\nFix these, then finish (see AGENTS.md)."}))
PY
