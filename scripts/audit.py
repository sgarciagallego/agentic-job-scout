#!/usr/bin/env python3
"""Check what drifts with no commit, and report it to one rolling issue per audit.

Design: docs/development/decisions/0015-scheduled-audits.md. Each audit is a subcommand, run on a
schedule by .github/workflows/audit.yml, or by hand:

  python3 scripts/audit.py repository                  # print the findings, change nothing
  python3 scripts/audit.py repository --issue --dry-run   # also say what it would do to the issue
  python3 scripts/audit.py repository --issue          # update the issue (the workflow does this)
  GITHUB_TOKEN=$(gh auth token) python3 scripts/audit.py repository --admin   # settings only an admin reads

It exits 1 when there are findings and 0 when there are none. With --issue it exits 0 once the issue
is up to date, findings or not, so a finding is an issue and never a red run. It exits 2 when the
audit could not run: an API that failed after three tries, an answer it cannot read, a missing token.

It reads GITHUB_REPOSITORY (owner/name) and GITHUB_TOKEN from the environment. Without a token it
only reads, and skips the checks that need one, naming them. The workflow runs it with python3 -I.

Text that GitHub or Scorecard returns (titles, names, paths) is untrusted. It reaches an issue only
through code(), which puts it in a code span on one line, so it cannot add a checkbox, hide a
finding, link, or mention anyone. Keys are percent-encoded, so they cannot close their comment.

A later audit adds itself with @audit(...) and its own checks, and a job in audit.yml; the
findings, the issue handling and the command line stay as they are.
"""

from __future__ import annotations

import argparse
import http.client
import itertools
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"
SCORECARD_API = "https://api.securityscorecards.dev/projects/github.com"
SERVER = "https://github.com"
USER_AGENT = "rolecrawl-audit (+https://github.com/sgarciagallego/rolecrawl/blob/main/scripts/audit.py)"
TRIES = 3
RETRY_SECONDS = 10
TIMEOUT_SECONDS = 20
MAX_PAGES = 10  # 1,000 items of any one kind, far more than this repository has
REPOSITORY_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")

# Where findings go (section 6 of the note).
LABEL = {"name": "audit", "color": "5319e7", "description": "Found by a scheduled audit (scripts/audit.py)"}
BOT = "github-actions[bot]"  # who opens the issues when the workflow runs
MAX_SHOWN = 150  # an issue body holds 65,536 characters; past this, keys are kept but not shown
MAX_TEXT = 120  # characters of one untrusted value
KEY_LINE = re.compile(r"<!-- key: ([^\s<>]+) -->\r?$", re.MULTILINE)  # an edit in the browser saves CRLF

# The repository audit's rules (section 3 of the note). Each is a rule, not an ignore list: changing
# one is an Ask change that records the owner's decision.
MAIN_RULESET = "Protect main"
MAIN_RULES = ("deletion", "non_fast_forward", "pull_request", "required_status_checks")
MAIN_TARGETS = ("~DEFAULT_BRANCH", "refs/heads/main")
MERGE_METHODS = ["squash"]
APPROVALS = 0
TAG_RULESET = "Protect release tags"
TAG_RULES = ("deletion", "non_fast_forward", "update")
TAG_TARGET = "refs/tags/v*"
REQUIRED_FROM = ("ci.yml", "change-rules.yml")  # every job in these is a required check
SCHEDULED = ("ci.yml", "codeql.yml", "scorecard.yml")
SCHEDULE_DAYS = 15
AUDIT_WORKFLOW = "audit.yml"
AUDIT_RUNS = 20
NOT_A_RESULT = ("cancelled", "skipped")  # a push to main cancels CI's scheduled run, and tests the same code
PASSED = ("success", "neutral")
DEPENDABOT = "dependabot[bot]"
DEPENDABOT_DAYS = 14
WAITS_BY_DESIGN = ("fedora-tools",)  # Dependabot groups that wait for Fedora's packages
CODEQL = "CodeQL"
# Scorecard's scores on 2026-12-22. A score of -1 (inconclusive) is skipped.
SCORECARD_FLOORS = {
    "Binary-Artifacts": 10,
    "Branch-Protection": 4,
    "CI-Tests": 10,
    "CII-Best-Practices": 0,
    "Code-Review": 0,
    "Contributors": 0,
    "Dangerous-Workflow": 10,
    "Dependency-Update-Tool": 10,
    "Fuzzing": 0,
    "License": 10,
    "Maintained": 0,
    "Packaging": 10,
    "Pinned-Dependencies": 9,
    "SAST": 10,
    "Security-Policy": 4,
    "Signed-Releases": 0,
    "Token-Permissions": 10,
    "Vulnerabilities": 10,
}


@dataclass(frozen=True)
class Setting:
    """One expected setting. `label` is how releases-and-ci.md's settings table names it; a test checks."""

    label: str
    field: str  # a dotted path into GET /repos/{owner}/{repo}
    expected: object


# The settings only an admin can read, checked with --admin. The rest are read on every run above.
ADMIN_SETTINGS = (
    Setting("Squash merging only", "allow_squash_merge", True),
    Setting("Squash merging only", "allow_merge_commit", False),
    Setting("Squash merging only", "allow_rebase_merge", False),
    Setting("title and body as the commit", "squash_merge_commit_title", "PR_TITLE"),
    Setting("title and body as the commit", "squash_merge_commit_message", "PR_BODY"),
    Setting("Merged branches deleted", "delete_branch_on_merge", True),
    Setting("Secret scanning", "security_and_analysis.secret_scanning.status", "enabled"),
    Setting("push protection", "security_and_analysis.secret_scanning_push_protection.status", "enabled"),
    Setting("security updates", "security_and_analysis.dependabot_security_updates.status", "enabled"),
)
DEPENDABOT_ALERTS = "Dependabot alerts"  # read from GET .../vulnerability-alerts: 204 on, 404 off
# The labels of the settings read on every run, as the settings table names them.
WEEKLY_SETTINGS = (MAIN_RULESET, TAG_RULESET, "Private vulnerability reporting")


class AuditError(Exception):
    """The audit could not run: the run is red, and the message says why."""


class NotFoundError(AuditError):
    """GitHub answered 404."""


class RefusedError(AuditError):
    """GitHub answered 401 or 403: a token is missing or lacks a permission."""


# What the audits and the issue handling need from GitHub; tests give a fake that records its calls.
class Client(Protocol):
    token: bool

    def get(self, path: str, **params: object) -> Any: ...
    def get_all(self, path: str, key: str | None = None, **params: object) -> list[Any]: ...
    def post(self, path: str, body: dict[str, Any]) -> Any: ...
    def patch(self, path: str, body: dict[str, Any]) -> Any: ...
    def outside(self, url: str) -> Any: ...


Opener = Callable[[urllib.request.Request, float], Any]


def _open(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310 - every address is built from API or SCORECARD_API


class GitHub:
    """GitHub's REST API, with the job's token if there is one, and three tries for a failure."""

    def __init__(self, token: str | None, opener: Opener = _open, sleep: Callable[[float], None] = time.sleep) -> None:
        self._token, self._opener, self._sleep = token, opener, sleep
        self.token = bool(token)

    def get(self, path: str, **params: object) -> Any:
        return self._call("GET", path, params)

    def get_all(self, path: str, key: str | None = None, **params: object) -> list[Any]:
        """Every item of a list, page by page. `key` names the list in an answer that wraps it."""
        items: list[Any] = []
        for page in range(1, MAX_PAGES + 1):
            answer = self._call("GET", path, {**params, "per_page": 100, "page": page})
            batch = answer[key] if key else answer
            items += batch
            if len(batch) < 100:
                break
        return items

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self._call("POST", path, {}, body)

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        return self._call("PATCH", path, {}, body)

    def outside(self, url: str) -> Any:
        """A JSON answer from a public API other than GitHub's, sent without the token."""
        return self._send(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), url)  # noqa: S310 - SCORECARD_API

    def _call(self, method: str, path: str, params: dict[str, object], body: object = None) -> Any:
        query = f"?{urllib.parse.urlencode(params)}" if params else ""
        url = f"{API}{path}{query}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, method=method)  # noqa: S310 - API is fixed
        request.add_header("User-Agent", USER_AGENT)
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if self._token:
            # Unredirected, so a redirect to another host never carries the token there.
            request.add_unredirected_header("Authorization", f"Bearer {self._token}")
        return self._send(request, f"{method} {path}")

    def _send(self, request: urllib.request.Request, what: str) -> Any:
        for attempt in range(1, TRIES + 1):
            try:
                with self._opener(request, TIMEOUT_SECONDS) as answer:
                    raw = answer.read()
                return json.loads(raw.decode("utf-8")) if raw else None
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise NotFoundError(f"{what} answered 404") from e
                if e.code in (401, 403):
                    raise RefusedError(f"{what} answered {e.code}: the token is missing or lacks a permission") from e
                if e.code < 500 or attempt == TRIES:
                    raise AuditError(f"{what} answered {e.code} after {attempt} tries") from e
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
                if attempt == TRIES:
                    raise AuditError(f"{what} failed after {TRIES} tries: {e}") from e
            self._sleep(RETRY_SECONDS)
        raise AuditError(f"{what} failed")  # never reached: the last try raises


class DryRun:
    """A client that reads as the real one does, and prints each write instead of making it."""

    def __init__(self, real: Client, out: Callable[[str], None] = print) -> None:
        self._real, self._out = real, out
        self.token = real.token

    def get(self, path: str, **params: object) -> Any:
        return self._real.get(path, **params)

    def get_all(self, path: str, key: str | None = None, **params: object) -> list[Any]:
        return self._real.get_all(path, key, **params)

    def outside(self, url: str) -> Any:
        return self._real.outside(url)

    def post(self, path: str, body: dict[str, Any]) -> Any:
        self._out(f"Would POST {path}:\n{_shown(body)}")
        return {"number": 0, **body}

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        self._out(f"Would PATCH {path}:\n{_shown(body)}")
        return body


def _shown(body: dict[str, Any]) -> str:
    return "\n".join(f"  {k}: {v}" for k, v in body.items())


# Findings


@dataclass(frozen=True)
class Finding:
    """One thing an audit found. `key` is stable from run to run; `text` is Markdown, with any
    untrusted value already passed through code(), and says what to do about it."""

    key: str
    text: str


def clean(value: object) -> str:
    """A value from outside as one short line, with no control characters (a terminal's or Markdown's)."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u200b-\u200f\u202a-\u202e\u2066-\u2069]+", " ", str(value)).strip()
    return text if len(text) <= MAX_TEXT else f"{text[: MAX_TEXT - 1]}…"


def code(value: object) -> str:
    """A value from outside, safe in an issue: a code span, so no Markdown, link or mention in it works.

    The fence is one backtick longer than the longest run inside, as CommonMark allows."""
    text = clean(value) or " "
    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") or fence != "`" else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def key(*parts: object) -> str:
    """A finding's key, percent-encoded so it never holds a space, `<`, `>` or `!` to close its comment."""
    return ":".join(urllib.parse.quote(clean(p), safe=":/.@_+=") for p in parts)


# The audits


@dataclass
class Context:
    """What every audit reads: the repository, GitHub, the clock and the clone."""

    repo: str
    gh: Client
    now: datetime
    root: Path = ROOT
    admin: bool = False
    skipped: list[str] = field(default_factory=list)  # checks that needed a token this run lacks

    @property
    def owner(self) -> str:
        return self.repo.split("/")[0]


@dataclass(frozen=True)
class Audit:
    name: str  # the subcommand, the job in audit.yml and the issue's marker
    title: str  # the rolling issue's title
    cron: str  # its line in audit.yml's schedule, in UTC
    about: str
    check: Callable[[Context], list[Finding]]
    admin_option: bool = False


AUDITS: dict[str, Audit] = {}


def audit(
    name: str, title: str, cron: str, about: str, admin_option: bool = False
) -> Callable[[Callable[[Context], list[Finding]]], Callable[[Context], list[Finding]]]:
    """Register an audit: its subcommand, issue title and schedule."""

    def register(check: Callable[[Context], list[Finding]]) -> Callable[[Context], list[Finding]]:
        AUDITS[name] = Audit(name, title, cron, about, check, admin_option)
        return check

    return register


def when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


# The repository audit


def required_checks(root: Path = ROOT) -> list[str]:
    """The `name:` of every job in the workflows whose jobs are all required, the matrix expanded."""
    names: list[str] = []
    for workflow in REQUIRED_FROM:
        names += job_names((root / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return names


def job_names(text: str) -> list[str]:
    """The checks a workflow's jobs report as, read from its text (the standard library has no YAML)."""
    body = text.split("\njobs:\n", 1)
    if len(body) < 2:
        raise AuditError("a required workflow has no jobs: section")
    names = []
    for block in re.split(r"\n(?=  [\w-]+:\s*\n)", "\n" + body[1]):
        job = re.match(r"\n?  ([\w-]+):\s*\n", block)
        if not job:
            continue
        found = re.search(r"^    name:\s*(.+?)\s*$", block, re.MULTILINE)
        name = found[1].strip("\"'") if found else job[1]
        names += expand(name, block)
    return names


def expand(name: str, block: str) -> list[str]:
    """A job's name for each value of its matrix, as GitHub names the checks."""
    variables = re.findall(r"\$\{\{\s*matrix\.(\w+)\s*\}\}", name)
    if not variables:
        return [name]
    choices = []
    for var in variables:
        listed = re.search(rf"^\s+{var}:\s*\[(.*?)\]", block, re.MULTILINE)
        if not listed:
            raise AuditError(f"the matrix of the job {name!r} has no list for {var}")
        choices.append([v.strip().strip("\"'") for v in listed[1].split(",") if v.strip()])
    names = []
    for values in itertools.product(*choices):
        filled = name
        for var, value in zip(variables, values, strict=True):
            filled = re.sub(rf"\$\{{\{{\s*matrix\.{var}\s*\}}\}}", value, filled)
        names.append(filled)
    return names


def rules_of(ruleset: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["type"]: r.get("parameters") or {} for r in ruleset.get("rules", [])}


def ruleset_basics(ruleset: dict[str, Any], targets: Iterable[str], rules: Iterable[str]) -> list[Finding]:
    """Active, aimed at the right refs, and holding every rule it should."""
    name, found = ruleset["name"], []
    if ruleset.get("enforcement") != "active":
        found.append(
            Finding(key("ruleset", name, "inactive"), f"The ruleset {code(name)} is not active. Set it to Active.")
        )
    include = ruleset.get("conditions", {}).get("ref_name", {}).get("include", [])
    if not set(include) & set(targets):
        found.append(
            Finding(
                key("ruleset", name, "target"),
                f"The ruleset {code(name)} targets {code(', '.join(include) or 'nothing')}, not {code(' or '.join(targets))}.",
            )
        )
    have = rules_of(ruleset)
    for rule in rules:
        if rule not in have:
            found.append(
                Finding(key("ruleset", name, "rule", rule), f"The ruleset {code(name)} lacks the rule {code(rule)}.")
            )
    return found


def main_ruleset(ruleset: dict[str, Any], expected: list[str]) -> list[Finding]:
    """Squash only, no approvals needed, up to date, and exactly the required checks CI's jobs give."""
    found = ruleset_basics(ruleset, MAIN_TARGETS, MAIN_RULES)
    rules = rules_of(ruleset)
    pr = rules.get("pull_request")
    if pr is not None and pr.get("allowed_merge_methods") != MERGE_METHODS:
        methods = ", ".join(pr.get("allowed_merge_methods") or [])
        found.append(Finding(key("ruleset:merge"), f"{MAIN_RULESET} allows {code(methods)} merges: allow squash only."))
    if pr is not None and pr.get("required_approving_review_count") != APPROVALS:
        count = pr.get("required_approving_review_count")
        found.append(Finding(key("ruleset:approvals"), f"{MAIN_RULESET} needs {code(count)} approvals, not 0."))
    checks = rules.get("required_status_checks")
    if checks is None:
        return found
    if not checks.get("strict_required_status_checks_policy"):
        found.append(Finding(key("ruleset:strict"), f"{MAIN_RULESET} no longer requires branches to be up to date."))
    required = [c.get("context", "") for c in checks.get("required_status_checks", [])]
    for check in expected:
        if check not in required:
            found.append(
                Finding(
                    key("ruleset:required", check),
                    f"{MAIN_RULESET} does not require the check {code(check)}, a job in {' or '.join(REQUIRED_FROM)}. Add it.",
                )
            )
    for check in required:
        if check not in expected:
            found.append(
                Finding(
                    key("ruleset:extra", check),
                    f"{MAIN_RULESET} requires {code(check)}, which no job in {' or '.join(REQUIRED_FROM)} reports. "
                    "Remove it, or a pull request can never merge.",
                )
            )
    return found


def check_rulesets(ctx: Context) -> list[Finding]:
    listed = {r["name"]: r["id"] for r in ctx.gh.get_all(f"/repos/{ctx.repo}/rulesets")}
    found = []
    for name in (MAIN_RULESET, TAG_RULESET):
        if name not in listed:
            found.append(Finding(key("ruleset", name, "missing"), f"The ruleset {code(name)} is missing."))
            continue
        ruleset = ctx.gh.get(f"/repos/{ctx.repo}/rulesets/{int(listed[name])}")
        if name == MAIN_RULESET:
            found += main_ruleset(ruleset, required_checks(ctx.root))
        else:
            found += ruleset_basics(ruleset, (TAG_TARGET,), TAG_RULES)
    return found


def check_private_reporting(ctx: Context) -> list[Finding]:
    path = f"/repos/{ctx.repo}/private-vulnerability-reporting"
    try:
        answer = ctx.gh.get(path)
    except RefusedError:
        # GitHub may refuse a token without Administration, which the job's token cannot have, where
        # it answers a request with no token at all.
        answer = ctx.gh.outside(f"{API}{path}")
    if answer.get("enabled") is True:
        return []
    return [
        Finding(
            key("private-reporting"),
            "Private vulnerability reporting is off, though SECURITY.md asks people to use it. "
            "Turn it on under Settings, Advanced Security.",
        )
    ]


def check_workflows(ctx: Context) -> list[Finding]:
    found = []
    for wf in ctx.gh.get_all(f"/repos/{ctx.repo}/actions/workflows", "workflows"):
        if wf.get("state") not in ("active", "deleted"):  # a deleted file's runs stay listed
            found.append(
                Finding(
                    key("workflow", wf.get("path", wf.get("name"))),
                    f"The workflow {code(wf.get('path') or wf.get('name'))} is {code(wf.get('state'))}. "
                    f"Turn it back on: {code('gh workflow enable ' + str(wf.get('id')))}.",
                )
            )
    return found


def runs_of(ctx: Context, workflow: str, **params: object) -> list[dict[str, Any]]:
    """A workflow's runs on main, newest first, or none when the workflow is not on main yet."""
    try:
        answer = ctx.gh.get(f"/repos/{ctx.repo}/actions/workflows/{workflow}/runs", branch="main", **params)
    except NotFoundError:
        return []
    return list(answer.get("workflow_runs", []))


def run_link(repo: str, run_id: object) -> str:
    return f"[run {int(str(run_id))}]({SERVER}/{repo}/actions/runs/{int(str(run_id))})"


def check_schedules(ctx: Context) -> list[Finding]:
    """The latest scheduled run of each workflow passed, and one came in the last SCHEDULE_DAYS."""
    found = []
    for workflow in SCHEDULED:
        runs = [
            r
            for r in runs_of(ctx, workflow, event="schedule", per_page=30)
            if r.get("status") == "completed" and r.get("conclusion") not in NOT_A_RESULT
        ]
        runs.sort(key=lambda r: when(r["created_at"]), reverse=True)
        if runs and runs[0].get("conclusion") not in PASSED:
            found.append(
                Finding(
                    key("schedule", workflow, "failed"),
                    f"The latest scheduled run of `{workflow}` ended {code(runs[0].get('conclusion'))}, in "
                    f"{run_link(ctx.repo, runs[0]['id'])}. Read its log and fix the cause.",
                )
            )
        if not runs or ctx.now - when(runs[0]["created_at"]) > timedelta(days=SCHEDULE_DAYS):
            found.append(
                Finding(
                    key("schedule", workflow, "missing"),
                    f"No scheduled run of `{workflow}` completed in the last {SCHEDULE_DAYS} days. "
                    "Check it is enabled, and that its schedule is on main.",
                )
            )
    return found


def check_audit_runs(ctx: Context) -> list[Finding]:
    """For each of audit.yml's jobs, the latest run of it that finished, among the last AUDIT_RUNS, passed."""
    latest: dict[str, tuple[str, object]] = {}
    runs = [r for r in runs_of(ctx, AUDIT_WORKFLOW, per_page=AUDIT_RUNS) if r.get("status") == "completed"]
    runs.sort(key=lambda r: when(r["created_at"]), reverse=True)
    for run in runs[:AUDIT_RUNS]:
        for job in ctx.gh.get_all(f"/repos/{ctx.repo}/actions/runs/{int(run['id'])}/jobs", "jobs"):
            if job.get("conclusion") not in NOT_A_RESULT and job.get("name") not in latest:
                latest[job["name"]] = (job.get("conclusion") or "", run["id"])
    return [
        Finding(
            key("schedule", AUDIT_WORKFLOW, name),
            f"The audit job {code(name)} last ended {code(conclusion)}, in {run_link(ctx.repo, run_id)}: "
            "that audit could not run. Read its log.",
        )
        for name, (conclusion, run_id) in sorted(latest.items())
        if conclusion not in PASSED
    ]


def check_codeql(ctx: Context) -> list[Finding]:
    if not ctx.gh.token:
        ctx.skipped.append("open CodeQL alerts, which need a token with security-events: read")
        return []
    alerts = ctx.gh.get_all(f"/repos/{ctx.repo}/code-scanning/alerts", state="open", tool_name=CODEQL)
    found = []
    for alert in alerts:
        number = int(alert["number"])
        where = (alert.get("most_recent_instance") or {}).get("location", {}).get("path", "")
        found.append(
            Finding(
                key("codeql", number),
                f"CodeQL alert [{number}]({SERVER}/{ctx.repo}/security/code-scanning/{number}): "
                f"{code(alert.get('rule', {}).get('id'))} in {code(where)}. Fix it, or dismiss it there with the reason.",
            )
        )
    return found


def check_scorecard(ctx: Context) -> list[Finding]:
    result = ctx.gh.outside(f"{SCORECARD_API}/{ctx.repo}")
    checks = result.get("checks") if isinstance(result, dict) else None
    if not checks:
        raise AuditError("Scorecard's answer lists no checks")
    found = [
        Finding(
            key("scorecard-missing", name),
            f"Scorecard no longer reports {code(name)}. Remove its floor from `SCORECARD_FLOORS`.",
        )
        for name in sorted(SCORECARD_FLOORS.keys() - {str(c.get("name")) for c in checks})
    ]
    for check in checks:
        name, score = str(check.get("name")), check.get("score")
        if name not in SCORECARD_FLOORS:
            found.append(
                Finding(
                    key("scorecard-floor", name),
                    f"Scorecard's check {code(name)} has no floor in `SCORECARD_FLOORS`. Give it today's score, {code(score)}.",
                )
            )
        elif isinstance(score, int) and score != -1 and score < SCORECARD_FLOORS[name]:
            found.append(
                Finding(
                    key("scorecard", name),
                    f"Scorecard's {code(name)} fell to {code(score)}, under its floor of {SCORECARD_FLOORS[name]}. "
                    "Read why at scorecard.dev, and fix it.",
                )
            )
    return found


def waits_by_design(pr: dict[str, Any]) -> bool:
    ref, title = str(pr.get("head", {}).get("ref", "")), str(pr.get("title", ""))
    return any(f"/{group}-" in ref or f"the {group} group" in title for group in WAITS_BY_DESIGN)


def check_dependabot(ctx: Context) -> list[Finding]:
    found = []
    for pr in ctx.gh.get_all(f"/repos/{ctx.repo}/pulls", state="open"):
        if pr.get("user", {}).get("login") != DEPENDABOT or waits_by_design(pr):
            continue
        age = ctx.now - when(pr["created_at"])
        if age > timedelta(days=DEPENDABOT_DAYS):
            number = int(pr["number"])
            found.append(
                Finding(
                    key("dependabot", number),
                    f"Dependabot's pull request [{number}]({SERVER}/{ctx.repo}/pull/{number}), {code(pr.get('title'))}, "
                    f"has waited {age.days} days. Merge it, or close it and say why.",
                )
            )
    return found


def dig(data: object, path: str) -> object:
    """The value at a dotted path in an API answer, or None."""
    for part in path.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def check_admin(ctx: Context) -> list[Finding]:
    """The settings only an admin can read (--admin, with the owner's login)."""
    repo = ctx.gh.get(f"/repos/{ctx.repo}")
    if "security_and_analysis" not in repo or "allow_squash_merge" not in repo:
        raise AuditError("--admin needs an admin's token: GITHUB_TOKEN=$(gh auth token)")
    found = [
        Finding(
            key("setting", s.field),
            f"{s.label}: `{s.field}` is {code(dig(repo, s.field))}, not {code(s.expected)}.",
        )
        for s in ADMIN_SETTINGS
        if dig(repo, s.field) != s.expected
    ]
    try:
        ctx.gh.get(f"/repos/{ctx.repo}/vulnerability-alerts")
    except NotFoundError:
        found.append(Finding(key("setting", "vulnerability-alerts"), f"{DEPENDABOT_ALERTS} are off."))
    return found


REPOSITORY_CHECKS: tuple[Callable[[Context], list[Finding]], ...] = (
    check_rulesets,
    check_private_reporting,
    check_workflows,
    check_schedules,
    check_audit_runs,
    check_codeql,
    check_scorecard,
    check_dependabot,
)


@audit(
    "repository",
    "Audit: repository",
    "23 7 * * 1",
    "The rulesets, private reporting, workflows and their scheduled runs, CodeQL, Scorecard and Dependabot.",
    admin_option=True,
)
def repository(ctx: Context) -> list[Finding]:
    found = [f for check in REPOSITORY_CHECKS for f in check(ctx)]
    return found + check_admin(ctx) if ctx.admin else found


# The rolling issue


def marker(name: str) -> str:
    return f"<!-- audit: {name} -->"


def keys_in(body: str) -> set[str]:
    """The keys of the findings an issue's body lists, whether or not someone ticked their boxes."""
    return set(KEY_LINE.findall(body or ""))


def ours(issue: dict[str, Any], name: str, owner: str) -> bool:
    """An issue this audit opened: its marker first in the body, by the workflow or the owner, not a pull request."""
    return (
        "pull_request" not in issue
        and (issue.get("body") or "").startswith(marker(name))
        and issue.get("user", {}).get("login") in (BOT, owner)
    )


def find_issues(ctx: Context, name: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """The audit's open issue, and its last closed one."""
    path = f"/repos/{ctx.repo}/issues"
    opened = [i for i in ctx.gh.get_all(path, labels=LABEL["name"], state="open") if ours(i, name, ctx.owner)]
    closed_page = ctx.gh.get(path, labels=LABEL["name"], state="closed", sort="created", direction="desc", per_page=100)
    closed = [i for i in closed_page if ours(i, name, ctx.owner)]
    newest = max(opened, key=lambda i: int(i["number"]), default=None)
    last_closed = max(closed, key=lambda i: int(i["number"]), default=None)
    return newest, last_closed


def this_run(repo: str) -> str:
    """A link to the workflow run, or words for a run by hand."""
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    return run_link(repo, run_id) if run_id.isdigit() else "a run by hand"


def body_for(spec: Audit, findings: list[Finding], previous: dict[str, Any] | None, ctx: Context) -> str:
    lines = [
        marker(spec.name),
        (
            f"The {spec.name} audit found these on {ctx.now:%Y-%m-%d}, in {this_run(ctx.repo)}. "
            "Each is a state: it goes when a run no longer sees it, and ticking its box changes nothing. "
            f"[What to do with a finding]({SERVER}/{ctx.repo}/blob/main/docs/development/releases-and-ci.md#scheduled-audits)."
        ),
        "",
    ]
    if previous:
        lines += [f"The previous issue for this audit: #{int(previous['number'])}.", ""]
    lines += [f"- [ ] {f.text} <!-- key: {f.key} -->" for f in findings[:MAX_SHOWN]]
    if len(findings) > MAX_SHOWN:
        lines += ["", f"And {len(findings) - MAX_SHOWN} more, not shown; run the audit by hand to see them all."]
        lines += [f"<!-- key: {f.key} -->" for f in findings[MAX_SHOWN:]]
    return "\n".join(lines) + "\n"


def listed(findings: list[Finding]) -> str:
    shown = [f"- {f.text}" for f in findings[:MAX_SHOWN]]
    more = [f"- and {len(findings) - MAX_SHOWN} more"] if len(findings) > MAX_SHOWN else []
    return "\n".join(shown + more)


def report(ctx: Context, spec: Audit, findings: list[Finding]) -> list[str]:
    """Bring the audit's issue up to date with this run (section 6 of the note), and say what changed."""
    issues = f"/repos/{ctx.repo}/issues"
    current, previous = find_issues(ctx, spec.name)
    if not findings:
        if current is None:
            return ["No findings, and no open issue: nothing to do."]
        number = int(current["number"])
        ctx.gh.post(f"{issues}/{number}/comments", {"body": f"All clear in {this_run(ctx.repo)}."})
        ctx.gh.patch(f"{issues}/{number}", {"state": "closed", "state_reason": "completed"})
        return [f"Closed #{number}: all clear."]
    if current is None:
        ensure_label(ctx)
        body = body_for(spec, findings, previous, ctx)
        made = ctx.gh.post(
            issues, {"title": spec.title, "body": body, "labels": [LABEL["name"]], "assignees": [ctx.owner]}
        )
        return [f"Opened #{int(made['number'])} with {len(findings)} findings."]
    number = int(current["number"])
    seen = keys_in(current.get("body") or "")
    new = [f for f in findings if f.key not in seen]
    done = []
    body = body_for(spec, findings, previous, ctx)
    if body != current.get("body"):
        ctx.gh.patch(f"{issues}/{number}", {"body": body})
        done.append(f"Rewrote #{number}: {len(findings)} findings.")
    if new:
        ctx.gh.post(f"{issues}/{number}/comments", {"body": f"New since the last run:\n\n{listed(new)}\n"})
        done.append(f"Commented on #{number}: {len(new)} new.")
    return done or [f"#{number} is up to date."]


def ensure_label(ctx: Context) -> None:
    try:
        ctx.gh.get(f"/repos/{ctx.repo}/labels/{LABEL['name']}")
    except NotFoundError:
        ctx.gh.post(f"/repos/{ctx.repo}/labels", dict(LABEL))


# The command line


def repository_name(env: dict[str, str]) -> str:
    """owner/name, from GITHUB_REPOSITORY, or from the clone's origin when run by hand."""
    name = env.get("GITHUB_REPOSITORY", "")
    if not name:
        url = subprocess.run(
            ["git", "-C", str(ROOT), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        ).stdout.strip()
        found = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
        name = found[1] if found else ""
    if not REPOSITORY_NAME.fullmatch(name):
        raise AuditError("set GITHUB_REPOSITORY to owner/name, or run it from a clone of a GitHub repository")
    return name


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="audit", required=True)
    for spec in AUDITS.values():
        one = sub.add_parser(spec.name, help=spec.about, description=spec.about)
        one.add_argument("--issue", action="store_true", help="update the audit's issue instead of only printing")
        one.add_argument(
            "--dry-run", action="store_true", help="with --issue, print what it would do and change nothing"
        )
        if spec.admin_option:
            one.add_argument("--admin", action="store_true", help="also check the settings only an admin can read")
    return parser.parse_args(argv)


def run(args: argparse.Namespace, gh: Client, repo: str, now: datetime, out: Callable[[str], None]) -> int:
    spec = AUDITS[args.audit]
    admin = bool(getattr(args, "admin", False))
    if args.issue and admin:
        raise AuditError("--admin prints only: the weekly issue holds what the workflow's token can read")
    if args.issue and not args.dry_run and not gh.token:
        raise AuditError("--issue needs GITHUB_TOKEN; add --dry-run to see what it would do")
    ctx = Context(repo, DryRun(gh, out) if args.dry_run else gh, now, admin=admin)
    findings = spec.check(ctx)
    for skipped in ctx.skipped:
        out(f"Skipped without a token: {skipped}.")
    if not args.issue:
        out(f"The {spec.name} audit found {len(findings) or 'nothing'}{':' if findings else '.'}")
        if findings:
            out(listed(findings))
        return 1 if findings else 0
    if ctx.skipped:
        out("This run skipped checks, so what follows may differ from the workflow's run.")
    for line in report(ctx, spec, findings):
        out(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    try:
        repo = repository_name(dict(os.environ))
        return run(args, GitHub(os.environ.get("GITHUB_TOKEN") or None), repo, datetime.now(UTC), print)
    except (AuditError, OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException) as e:
        print(f"The {args.audit} audit could not run: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
