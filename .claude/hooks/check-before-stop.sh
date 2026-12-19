#!/usr/bin/env bash
# Claude Code Stop hook: before Claude says it's finished, run the project's checks on uncommitted
# work. AGENTS.md asks for this, but an instruction holds most of the time, not every time.
#
# Silent when there's nothing to check (no pre-commit, or no uncommitted changes) and when the checks
# pass. When they fail, it blocks the stop and hands Claude the output to fix. If Claude is already
# continuing because of this hook, it reports the failure to the user instead of blocking again, so
# it can never loop.

set -u
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0

input=$(cat)
command -v pre-commit >/dev/null 2>&1 || exit 0
[ -n "$(git status --porcelain 2>/dev/null)" ] || exit 0

output=$(pre-commit run --all-files 2>&1) && exit 0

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
