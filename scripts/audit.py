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

Text that GitHub, Scorecard, npm, Python's release cycle, Claude Code's docs or a Trivy report returns
(titles, names, paths, versions, vulnerability IDs) is untrusted. It reaches an issue only
through code(), which puts it in a code span on one line, so it cannot add a checkbox, hide a
finding, link, or mention anyone. Keys are percent-encoded, so they cannot close their comment.

The dependencies audit's --image-refs prints each published image and platform by digest, for the
workflow's Trivy steps. Each digest is checked against sha256:<64 hex> first, so nothing else from the
registry reaches the workflow.

A later audit adds itself with @audit(...) and its own checks, and a job in audit.yml; the findings,
the issue handling and the command line stay as they are.
"""

from __future__ import annotations

import argparse
import codecs
import hashlib
import html
import http.client
import itertools
import json
import logging
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"
SCORECARD_API = "https://api.securityscorecards.dev/projects/github.com"
SERVER = "https://github.com"
USER_AGENT = "rolecrawl-audit (+https://github.com/sgarciagallego/rolecrawl/blob/main/scripts/audit.py)"
TRIES = 3
RETRY_SECONDS = 10
TIMEOUT_SECONDS = 20
MAX_PAGES = 10  # 1,000 items of any one kind, far more than this repository has
MAX_BYTES = 8 * 1024 * 1024  # the most of one answer read; npm's answer for Claude Code is about 0.5 MB
REPOSITORY_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")

# Where findings go (releases-and-ci.md, Scheduled audits).
LABEL = {"name": "audit", "color": "5319e7", "description": "Found by a scheduled audit (scripts/audit.py)"}
BOT = "github-actions[bot]"  # who opens the issues when the workflow runs
MAX_SHOWN = 150  # an issue body holds 65,536 characters; past this, keys are kept but not shown
MAX_TEXT = 120  # characters of one untrusted value
KEY_LINE = re.compile(r"<!-- key: ([^\s<>]+) -->\r?$", re.MULTILINE)  # an edit in the browser saves CRLF

# The repository audit's rules. Each is a rule, not an ignore list: changing
# one is an Ask change that records the maintainer's decision.
MAIN_RULESET = "Protect main"
MAIN_RULES = ("deletion", "non_fast_forward", "pull_request", "required_status_checks")
MAIN_TARGETS = ("~DEFAULT_BRANCH", "refs/heads/main")
MERGE_METHODS = ["squash"]
APPROVALS = 0
TAG_RULESET = "Protect release tags"
TAG_RULES = ("deletion", "non_fast_forward", "update")
TAG_TARGET = "refs/tags/v*"
CI = "ci.yml"
REQUIRED_FROM = (CI, "change-rules.yml")  # every job in these is a required check, but for the next line's
# How the name of each optional check starts: it runs, and a pull request may merge without it (decision 0032).
OPTIONAL_CHECKS = ("Tests on macos-latest",)
OPTIONAL_MINUTES = 45  # that job's timeout-minutes in ci.yml; a test compares
OPTIONAL_RUNS = 100  # the most of CI's runs on main read for them; it stops once each check has a result
SCHEDULED = (CI, "codeql.yml", "scorecard.yml")
SCHEDULE_DAYS = 15
AUDIT_WORKFLOW = "audit.yml"
AUDIT_RUNS = 100  # the most that GitHub lists at once: the platforms audit alone runs every day
NOT_A_RESULT = ("cancelled", "skipped")  # someone stopped it, GitHub had no machine for it, or it had nothing to do
PASSED = ("success", "neutral")
DEPENDABOT = "dependabot[bot]"
DEPENDABOT_DAYS = 14
WAITS_BY_DESIGN = ("fedora-tools",)  # Dependabot groups that wait for Fedora's packages
CODEQL = "CodeQL"
# The lowest score the project accepts for each of Scorecard's checks. A score of -1 (inconclusive) is skipped.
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


# The dependencies audit's rules.
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*([^\s#]+)", re.MULTILINE)
NPM = "https://registry.npmjs.org"
CLAUDE_CODE_PACKAGES = ("@anthropic-ai/claude-code-linux-x64", "@anthropic-ai/claude-code-linux-arm64")
RELEASE = re.compile(r"\d+\.\d+\.\d+")  # a release, not a prerelease
PIN_DAYS = 30
COOLDOWN_DAYS = 7  # as Dependabot's cooldown
RELEASE_CYCLE = "https://peps.python.org/api/release-cycle.json"
SUPPORTED = ("bugfix", "security")
MATRIX = re.compile(r"(?m)^\s+python:\s*\[(.*?)\]")
MODEL_CONFIG = "https://code.claude.com/docs/en/model-config.md"
ALIAS_ROW = "Anthropic API"
# In ai.py: the model that Claude Code is asked for while no setting names one.
PICK = re.compile(r'name="claude-code",.*?\bpick="([^"]+)"', re.S)
# The model each alias gave when the golden cases last passed: 2026-12-22. Changed only by a pull request
# whose body holds a golden run that passed on the new model.
REVIEWED_MODELS = {"sonnet": "Sonnet 5.6"}
REGISTRY = "https://ghcr.io"
IMAGES = {"api": "latest", "claude_code": "latest-claude-code"}  # the output name and the tag
PLATFORMS = ("amd64", "arm64")
INDEX_TYPES = "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
TOOL_SECONDS = 300
STALE_IMAGE = (
    "If Dependabot's pull request for the base image's digest is open, or merged with no release since, "
    "release a patch with `Release-As: <next patch>` in a pull request's body. Otherwise run `publish image` "
    "by hand with the latest release's tag, such as `v5.0.1`, which updates the packages the Dockerfile installs."
)

# The links audit's rules.
LINK_HOSTS_AT_ONCE = 8
LINK_GAP_SECONDS = 1.0  # between two requests to one host
LINK_RETRY_SECONDS = 30
LINK_BYTES = 5 * 1024 * 1024  # the most of one page read, to compare quotations with
ROBOTS_BYTES = 512 * 1024  # RFC 9309 asks a crawler to parse at least 500 KiB
REDIRECTS = 5
MAX_CRAWL_DELAY = 30  # seconds; a site that asks for more is listed, so the job ends in its time
ROBOTS_NAME = "rolecrawl-audit"  # the product token robots.txt rules name, the start of USER_AGENT
BROKEN = (404, 410)
MOVED = (301, 308)
QUOTE_MIN = 12
QUOTATION = re.compile(rf'"([^"\n]{{{QUOTE_MIN},}}?)"|\u201c([^\u201d\n]{{{QUOTE_MIN},}}?)\u201d')
ELLIPSIS = re.compile(r"\.\.\.|\u2026")
# A Markdown link's target, a reference definition's, an autolink, or an HTML link's, to an outside address.
LINK = re.compile(
    r"\]\(<?(https?://[^\s)>]+(?:\([^\s)]*\)[^\s)>]*)*)|^\[[^\]]+\]:\s*<?(https?://\S+?)>?$|<(https?://[^\s>]+)>"
    r'|\bhref="(https?://[^"\s]+)"',
    re.M,
)

# The ratchets audit's rules: each limit in pyproject.toml, by its table and rule.
LIMITS = {
    "max-complexity": ("mccabe", "C901"),
    "max-branches": ("pylint", "PLR0912"),
    "max-returns": ("pylint", "PLR0911"),
    "max-args": ("pylint", "PLR0913"),
    "max-statements": ("pylint", "PLR0915"),
}
RUFF_COUNT = re.compile(r"\((\d+) > \d+\)")
COVERAGE_OVER = 2  # points over the floor that make a finding
COVERAGE_MARGIN = 1  # the floor is set this far under the total, for small differences between Pythons
TESTS_SECONDS = 900
SECRETS = ("GITHUB_TOKEN", "GH_TOKEN")  # kept from Ruff and the tests, which need neither

# The quarterly review (.github/audit/quarterly-review.md).
REVIEW_BODY = ROOT / ".github" / "audit" / "quarterly-review.md"
LAST_REVIEW = "{last_review}"  # where the body names the day the previous review was opened
QUARTER_LINE = re.compile(r"^<!-- quarter: (\d{4} Q[1-4]) -->\r?$", re.MULTILINE)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")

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
    def outside(self, url: str, headers: dict[str, str] | None = None, *, text: bool = False) -> Any: ...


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

    def outside(self, url: str, headers: dict[str, str] | None = None, *, text: bool = False) -> Any:
        """A JSON answer, or with `text` the page, from a public address other than GitHub's API.

        It never carries the job's token. `headers` are kept off any redirect, as the token is."""
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - fixed addresses only
        for name, value in (headers or {}).items():
            request.add_unredirected_header(name, value)
        return self._send(request, url.split("?", 1)[0], text=text)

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

    def _send(self, request: urllib.request.Request, what: str, text: bool = False) -> Any:
        for attempt in range(1, TRIES + 1):
            try:
                with self._opener(request, TIMEOUT_SECONDS) as answer:
                    raw = answer.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise AuditError(f"{what} answered with more than {MAX_BYTES} bytes")
                if text:
                    return raw.decode("utf-8", errors="replace")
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

    def outside(self, url: str, headers: dict[str, str] | None = None, *, text: bool = False) -> Any:
        return self._real.outside(url, headers, text=text)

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
    skipped: list[str] = field(default_factory=list)  # checks that needed a token or a tool this run lacks
    env: dict[str, str] = field(default_factory=lambda: dict(os.environ))
    command: Callable[[list[str]], int | None] = field(default_factory=lambda: run_tool)  # defined below
    links: Any = None  # the links audit's fetcher; tests give one with a fake opener
    output: Callable[[list[str]], tuple[int, str]] = field(default_factory=lambda: tool_output)  # defined below
    unchecked: list[str] = field(default_factory=list)  # what could not be checked: listed, not a finding
    said: list[str] = field(default_factory=list)  # what the run's log shows whether or not there is a finding
    read: Callable[[Context], Reading] = field(default_factory=lambda: read_for_real)  # defined below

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
    image_refs_option: bool = False
    review: bool = False  # opens a review issue each quarter, not a rolling issue of findings


AUDITS: dict[str, Audit] = {}


def audit(
    name: str,
    title: str,
    cron: str,
    about: str,
    admin_option: bool = False,
    image_refs_option: bool = False,
    review: bool = False,
) -> Callable[[Callable[[Context], list[Finding]]], Callable[[Context], list[Finding]]]:
    """Register an audit: its subcommand, issue title and schedule."""

    def register(check: Callable[[Context], list[Finding]]) -> Callable[[Context], list[Finding]]:
        AUDITS[name] = Audit(name, title, cron, about, check, admin_option, image_refs_option, review)
        return check

    return register


def when(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


# The repository audit


def is_optional(check: str) -> bool:
    return check.startswith(OPTIONAL_CHECKS)


def required_checks(root: Path = ROOT) -> list[str]:
    """The `name:` of every job in REQUIRED_FROM that is not optional, the matrix expanded."""
    names: list[str] = []
    for workflow in REQUIRED_FROM:
        names += job_names((root / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return [name for name in names if not is_optional(name)]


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
    """Squash only, no approvals needed, up to date, and exactly the checks of CI's jobs that are not optional."""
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
        if is_optional(check):
            found.append(
                Finding(
                    key("ruleset:optional", check),
                    f"{MAIN_RULESET} requires {code(check)}, which is optional (`OPTIONAL_CHECKS`). "
                    "Remove it, or a pull request waits whenever GitHub has no machine for it.",
                )
            )
        elif check not in expected:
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
    # GitHub matches the branch by name alone, so a pull request from a fork's main is listed as well.
    return [r for r in answer.get("workflow_runs", []) if not str(r.get("event")).startswith("pull_request")]


def run_link(repo: str, run_id: object) -> str:
    return f"[run {int(str(run_id))}]({SERVER}/{repo}/actions/runs/{int(str(run_id))})"


def jobs_of(ctx: Context, run: dict[str, Any], **params: object) -> list[dict[str, Any]]:
    return ctx.gh.get_all(f"/repos/{ctx.repo}/actions/runs/{int(run['id'])}/jobs", "jobs", **params)


def failed_on_optional_only(ctx: Context, run: dict[str, Any]) -> bool:
    """Whether optional checks alone kept a run from passing: check_optional judges those."""
    ended = [j for j in jobs_of(ctx, run) if j.get("conclusion") not in (*PASSED, "skipped")]
    return bool(ended) and all(is_optional(str(j.get("name"))) for j in ended)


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
        failed = bool(runs) and runs[0].get("conclusion") not in PASSED
        if failed and not (workflow == CI and failed_on_optional_only(ctx, runs[0])):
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


def optional_result(job: dict[str, Any]) -> str:
    """How an optional check's job ended, or "" when that says nothing about the code.

    GitHub calls three ends "cancelled": it found no machine, so the job has no steps; someone stopped it; or it ran
    for its whole time limit, which is a failure. Only how long it ran tells the last two apart. Someone can also stop
    the job after its tests failed on the older Python, and that failure counts.
    """
    conclusion = job.get("conclusion")
    if conclusion == "cancelled" and job.get("steps"):
        if any(step.get("conclusion") == "failure" for step in job["steps"]):
            return "failure"
        ran = when(job["completed_at"]) - when(job["started_at"])
        return "timed_out" if ran >= timedelta(minutes=OPTIONAL_MINUTES) else ""
    return "" if conclusion in NOT_A_RESULT else str(conclusion or "")  # none while it waits or runs


def check_optional(ctx: Context) -> list[Finding]:
    """Each optional check passed the last time it ran on main, in the last SCHEDULE_DAYS: no merge waits for it."""
    names = [
        n for n in job_names((ctx.root / ".github" / "workflows" / CI).read_text(encoding="utf-8")) if is_optional(n)
    ]
    latest: dict[str, tuple[str, object]] = {}
    runs = [
        r
        for r in runs_of(ctx, CI, per_page=OPTIONAL_RUNS)
        if ctx.now - when(r["created_at"]) <= timedelta(days=SCHEDULE_DAYS)
    ]  # unfinished ones too: one job can have failed while another waits for a machine
    for run in sorted(runs, key=lambda r: when(r["created_at"]), reverse=True):
        # Every try, the newest first: a failure still counts when GitHub had no Mac for the try after it.
        for job in sorted(jobs_of(ctx, run, filter="all"), key=lambda j: int(j["run_attempt"]), reverse=True):
            if job.get("name") in names and job["name"] not in latest and (result := optional_result(job)):
                latest[job["name"]] = (result, run["id"])
        if len(latest) == len(names):
            break
    found = []
    for name in names:
        if name not in latest:
            found.append(
                Finding(
                    key("optional", name, "missing"),
                    f"The optional check {code(name)} has no result on main in the last {SCHEDULE_DAYS} days. GitHub "
                    f"may have had no machine for it. Re-run that job in the latest run of `{CI}` on main.",
                )
            )
        elif latest[name][0] not in PASSED:
            conclusion, run_id = latest[name]
            found.append(
                Finding(
                    key("optional", name, "failed"),
                    f"The optional check {code(name)} last ended {code(conclusion)} on main, in "
                    f"{run_link(ctx.repo, run_id)}. No merge waits for it: read its log, and fix the cause before the "
                    "next release.",
                )
            )
    return found


def check_audit_runs(ctx: Context) -> list[Finding]:
    """For each of audit.yml's jobs, the latest run of it that finished, among the last AUDIT_RUNS, passed."""
    latest: dict[str, tuple[str, object]] = {}
    runs = [r for r in runs_of(ctx, AUDIT_WORKFLOW, per_page=AUDIT_RUNS) if r.get("status") == "completed"]
    runs.sort(key=lambda r: when(r["created_at"]), reverse=True)
    for run in runs[:AUDIT_RUNS]:
        if len(latest) == len(AUDITS):
            break
        for job in jobs_of(ctx, run):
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
    """The settings only an admin can read (--admin, with an admin's login)."""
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
    check_optional,
    check_audit_runs,
    check_codeql,
    check_scorecard,
    check_dependabot,
)


@audit(
    "repository",
    "Audit: repository",
    "23 7 * * 1",
    "The rulesets, private reporting, workflows, their scheduled runs and optional checks, CodeQL, Scorecard and Dependabot.",
    admin_option=True,
)
def repository(ctx: Context) -> list[Finding]:
    found = [f for check in REPOSITORY_CHECKS for f in check(ctx)]
    return found + check_admin(ctx) if ctx.admin else found


# The dependencies audit


def versions(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def check_archived_actions(ctx: Context) -> list[Finding]:
    """Every action a workflow uses still has a repository, and it is not archived."""
    repos: set[str] = set()
    for path in sorted((ctx.root / ".github" / "workflows").glob("*.yml")):
        for used in USES.findall(path.read_text(encoding="utf-8")):
            if not used.startswith(("./", "docker://")):
                repos.add("/".join(used.split("@", 1)[0].split("/")[:2]))
    found = []
    for repo in sorted(r for r in repos if REPOSITORY_NAME.fullmatch(r)):
        try:
            archived = ctx.gh.get(f"/repos/{repo}").get("archived") is True
        except NotFoundError:
            found.append(
                Finding(key("action", repo, "missing"), f"The action {code(repo)} no longer exists. Replace it.")
            )
            continue
        if archived:
            found.append(
                Finding(
                    key("action", repo, "archived"),
                    f"The action {code(repo)} is archived, so it gets no more fixes. Replace it, or remove the step.",
                )
            )
    return found


def published(ctx: Context, package: str) -> dict[str, datetime]:
    """Each release of an npm package, and when it was published: its `time` field, prereleases left out."""
    answer = ctx.gh.outside(f"{NPM}/{package}")
    times = answer.get("time") if isinstance(answer, dict) else None
    if not isinstance(times, dict):
        raise AuditError(f"the npm registry's answer for {package} has no time field")
    return {v: when(str(t)) for v, t in times.items() if RELEASE.fullmatch(v)}


def check_claude_code_pin(ctx: Context) -> list[Finding]:
    """CLAUDE_CODE_VERSION is no more than PIN_DAYS older than the newest release past its cooldown."""
    pinned = re.search(r"^ARG CLAUDE_CODE_VERSION=(\S+)$", (ctx.root / "Dockerfile").read_text(encoding="utf-8"), re.M)
    if not pinned:
        raise AuditError("the Dockerfile has no ARG CLAUDE_CODE_VERSION")
    amd64, arm64 = (published(ctx, package) for package in CLAUDE_CODE_PACKAGES)
    if pinned[1] not in amd64:
        return [
            Finding(
                key("claude-code", "unpublished"),
                f"The Dockerfile pins Claude Code {code(pinned[1])}, which `{CLAUDE_CODE_PACKAGES[0]}` never published.",
            )
        ]
    ready = [v for v, t in amd64.items() if v in arm64 and ctx.now - t >= timedelta(days=COOLDOWN_DAYS)]
    if not ready:
        return []
    newest = max(ready, key=versions)
    if amd64[newest] - amd64[pinned[1]] <= timedelta(days=PIN_DAYS):
        return []
    behind = (amd64[newest] - amd64[pinned[1]]).days
    return [
        Finding(
            key("claude-code", "behind"),
            f"The Dockerfile pins Claude Code {code(pinned[1])}, published {behind} days before {code(newest)}. "
            "Set `CLAUDE_CODE_VERSION` and both hashes to the newer one, as the Dockerfile's comment says.",
        )
    ]


def check_pythons(ctx: Context) -> list[Finding]:
    """CI tests every supported Python that requires-python allows, and none past its end."""
    matrix_line = re.search(MATRIX, (ctx.root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    project = tomllib.loads((ctx.root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lowest = re.fullmatch(r">=\s*(\d+\.\d+)", str(project.get("requires-python", "")))
    if not matrix_line or not lowest:
        raise AuditError("ci.yml has no python matrix, or requires-python is not >=X.Y")
    matrix = [v.strip().strip("\"'") for v in matrix_line[1].split(",") if v.strip()]
    cycle = ctx.gh.outside(RELEASE_CYCLE)
    if not isinstance(cycle, dict) or not cycle:
        raise AuditError("Python's release cycle answered with no versions")
    status = {v: str((info or {}).get("status")) for v, info in cycle.items() if re.fullmatch(r"\d+\.\d+", v)}
    found = [
        Finding(
            key("python", v, "missing"),
            f"Python {code(v)} is in {code(status[v])}, but CI's matrix lacks it. "
            "Add it to the matrix, the classifiers and the test lock, as releases-and-ci.md says.",
        )
        for v in sorted(status, key=versions)
        if status[v] in SUPPORTED and versions(v) >= versions(lowest[1]) and v not in matrix
    ]
    for v in sorted({*matrix, lowest[1]}, key=versions):
        if status.get(v) == "end-of-life":
            found.append(
                Finding(
                    key("python", v, "end-of-life"),
                    f"Python {code(v)} has reached its end of life. Drop it from the matrix and the classifiers, "
                    "and raise `requires-python` past it, in a change of its own.",
                )
            )
    return found


def alias_row(page: str) -> dict[str, str] | None:
    """The `Anthropic API` row of the page's alias table, by alias, or None when it cannot be read."""
    header: list[str] = []
    for line in page.splitlines():
        if not line.startswith("|"):
            header = []
            continue
        cells = [cell.strip().strip("`").strip() for cell in line.strip().strip("|").split("|")]
        if cells and cells[0] == "Provider":
            header = cells
        elif header and cells[0] == ALIAS_ROW and len(cells) == len(header):
            return dict(zip(header[1:], cells[1:], strict=True))
    return None


def check_review_model(ctx: Context) -> list[Finding]:
    """The alias rolecrawl picks for Claude Code still gives the model the golden cases last passed on."""
    table = (ctx.root / "src" / "rolecrawl" / "ai.py").read_text(encoding="utf-8")
    aliases = PICK.findall(table)
    if not aliases:
        raise AuditError(
            "no model of rolecrawl's choice for Claude Code was found in ai.py: fix `PICK` in scripts/audit.py"
        )
    page = ctx.gh.outside(MODEL_CONFIG, text=True)
    row = alias_row(page if isinstance(page, str) else "")
    found = []
    for alias in aliases:
        if row is None or alias not in row:
            found.append(
                Finding(
                    key("model", alias, "unread"),
                    f"The alias table in [Claude Code's model configuration]({MODEL_CONFIG}) has no "
                    f"{code(ALIAS_ROW)} row for {code(alias)}. Read the page, and fix `alias_row` in scripts/audit.py.",
                )
            )
        elif row[alias] != REVIEWED_MODELS.get(alias):
            found.append(
                Finding(
                    key("model", alias, row[alias]),
                    f"The alias {code(alias)} now gives {code(row[alias])}, not {code(REVIEWED_MODELS.get(alias))}, "
                    "which the golden cases last passed on. Run them on main's tip, then open a pull request "
                    "that updates `REVIEWED_MODELS` with the run in its body.",
                )
            )
    return found


def image_refs(ctx: Context) -> tuple[dict[str, str], list[Finding]]:
    """Each published image and platform by its digest, read from the registry with its anonymous token."""
    repo = ctx.repo.lower()
    token = ctx.gh.outside(f"{REGISTRY}/token?scope=repository:{repo}:pull")
    if not isinstance(token, dict) or not isinstance(token.get("token"), str):
        raise AuditError("the registry gave no pull token")
    headers = {"Authorization": f"Bearer {token['token']}", "Accept": INDEX_TYPES}
    refs: dict[str, str] = {}
    found = []
    for name, tag in IMAGES.items():
        index = ctx.gh.outside(f"{REGISTRY}/v2/{repo}/manifests/{tag}", headers=headers)
        manifests = index.get("manifests", []) if isinstance(index, dict) else []
        for arch in PLATFORMS:
            digest = next(
                (
                    str(m.get("digest"))
                    for m in manifests
                    if isinstance(m, dict)
                    and isinstance(m.get("platform"), dict)
                    and (m["platform"].get("os"), m["platform"].get("architecture")) == ("linux", arch)
                ),
                "",
            )
            if DIGEST.fullmatch(digest):
                refs[f"{name}_{arch}"] = f"ghcr.io/{repo}@{digest}"
            else:
                found.append(
                    Finding(
                        key("image", tag, arch, "missing"),
                        f"`ghcr.io/{repo}:{tag}` has no image for linux/{arch}. {STALE_IMAGE}",
                    )
                )
    return refs, found


def check_vulnerabilities(ctx: Context, refs: dict[str, str]) -> list[Finding]:
    """Trivy's reports, one per image and platform, each with every fixed critical or high vulnerability."""
    folder = ctx.env.get("TRIVY_REPORTS")
    if not folder:
        ctx.skipped.append("the images' vulnerabilities, which Trivy scans in the workflow (TRIVY_REPORTS)")
        return []
    found = []
    for name in refs:
        report = json.loads((Path(folder) / f"{name}.json").read_text(encoding="utf-8"))
        ids = sorted(
            {
                str(v.get("VulnerabilityID"))
                for result in report.get("Results") or []
                for v in result.get("Vulnerabilities") or []
            }
        )
        if ids:
            tag, arch = IMAGES[name.rsplit("_", 1)[0]], name.rsplit("_", 1)[1]
            found.append(
                Finding(
                    key("image", tag, arch, "vulnerable"),
                    f"`ghcr.io/{ctx.repo.lower()}:{tag}` for linux/{arch} has {len(ids)} critical or high "
                    f"vulnerabilities with a fix: {code(', '.join(ids))}. {STALE_IMAGE}",
                )
            )
    return found


def check_provenance(ctx: Context) -> list[Finding]:
    """`gh attestation verify` passes for each image, as SLSA asks a consumer to check."""
    found = []
    for tag in IMAGES.values():
        image = f"oci://ghcr.io/{ctx.repo.lower()}:{tag}"
        result = ctx.command(["gh", "attestation", "verify", image, "--owner", ctx.owner])
        if result is None:
            if ctx.env.get("GITHUB_ACTIONS") == "true":
                raise AuditError("gh is missing from the runner")
            ctx.skipped.append("the images' provenance, which needs gh")
            return []
        if result != 0:
            found.append(
                Finding(
                    key("image", tag, "provenance"),
                    f"`gh attestation verify {image} --owner {ctx.owner}` fails. Read its output, "
                    "then run `publish image` by hand with the latest release's tag, such as `v5.0.1`.",
                )
            )
    return found


def run_tool(argv: list[str]) -> int | None:
    """A tool's exit code, or None when it is missing. Its output is untrusted and never read."""
    try:
        return subprocess.run(argv, capture_output=True, timeout=TOOL_SECONDS, check=False).returncode
    except FileNotFoundError:
        return None


@audit(
    "dependencies",
    "Audit: dependencies",
    "37 7 * * 1",
    "Archived actions, the Claude Code pin, Python versions, the review's model, and the images' "
    "vulnerabilities and provenance.",
    image_refs_option=True,
)
def dependencies(ctx: Context) -> list[Finding]:
    found = check_archived_actions(ctx) + check_claude_code_pin(ctx) + check_pythons(ctx) + check_review_model(ctx)
    refs, missing = image_refs(ctx)
    return found + missing + check_vulnerabilities(ctx, refs) + check_provenance(ctx)


# The links audit


def pages(root: Path = ROOT) -> list[Path]:
    """The written pages whose links are checked: those of written_pages() in tests/test_documentation.py,
    without the decisions, whose sources are in sources.md. A test keeps the two lists equal, as a script never imports
    from tests/.
    """
    found = [p for p in root.glob("*.md") if p.name not in ("CHANGELOG.md", "CODE_OF_CONDUCT.md")]
    found += [
        *(root / "docs").rglob("*.md"),
        *(root / ".agents").rglob("*.md"),
        *(root / ".claude" / "agents").glob("*.md"),
    ]
    found += [*(root / ".github").rglob("*.md"), *(root / ".github" / "ISSUE_TEMPLATE").glob("*.yml")]
    decisions = root / "docs" / "development" / "decisions"
    return sorted(p for p in found if decisions not in p.parents)


def quoted_pages(root: Path = ROOT) -> list[Path]:
    """The pages whose quotations are checked: the development pages and the checklists, without the decisions."""
    return [p for p in pages(root) if (root / "docs" / "development") in p.parents]


def outside_code(text: str) -> list[tuple[str, str]]:
    """Each line of a page, and the same line with fenced blocks and code spans blanked to spaces.

    The blanked line keeps every position, so a quotation found on it can be read from the line itself,
    with any code span inside it, while a quotation or a link inside code is never found."""
    lines, fence = [], ""
    for line in text.splitlines():
        opening = re.match(r"\s*(```|~~~)", line)
        if fence:
            fence = "" if opening and opening[1] == fence else fence
            lines.append(("", ""))
        elif opening:
            fence = opening[1]
            lines.append(("", ""))
        else:
            lines.append((line, re.sub(r"(`+)(?!`).*?(?<!`)\1(?!`)", lambda m: " " * len(m[0]), line)))
    return lines


def links_in(path: Path) -> list[tuple[int, str]]:
    """Each outside address a page links to, with its line, without its fragment."""
    found = []
    for number, (_, line) in enumerate(outside_code(path.read_text(encoding="utf-8")), 1):
        for match in LINK.finditer(line):
            url = next(group for group in match.groups() if group)
            found.append((number, url.split("#", 1)[0]))
    return found


@dataclass(frozen=True)
class Quotation:
    page: str
    line: int
    words: str  # as the page quotes it
    source: str  # the first outside link after it on the same line


def quotations_in(path: Path, root: Path = ROOT) -> list[Quotation]:
    """Each quotation of QUOTE_MIN characters or more that has an outside link after it on its line."""
    found = []
    for number, (raw, line) in enumerate(outside_code(path.read_text(encoding="utf-8")), 1):
        for match in QUOTATION.finditer(line):
            after = LINK.search(line, match.end())
            if after:
                url = next(group for group in after.groups() if group).split("#", 1)[0]
                words = raw[match.start() + 1 : match.end() - 1]
                found.append(Quotation(path.relative_to(root).as_posix(), number, words, url))
    return found


def normalise(text: str) -> str:
    """Text as a quotation is compared: no tags, emphasis, link targets or MyST roles; straight quotes;
    whitespace collapsed; case folded."""
    text = re.sub(r"<[A-Za-z/!?][^<>]*>", "", text)  # a tag, not a bare < in prose
    text = html.unescape(text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"\{[\w:.-]+\}`", "`", text)
    text = re.sub(r"[*_`\[\]\\]", "", text)
    text = re.sub(r"[\u2018\u2019]", "'", re.sub(r"[\u201c\u201d]", '"', text))
    return re.sub(r"\s+", " ", text).strip().casefold()


@dataclass
class Fetched:
    """What one address gave: a page, a finding, or a reason it could not be checked."""

    broken: str = ""  # why the link is broken: a finding
    unchecked: str = ""  # why it could not be checked: listed, not a finding
    moved_to: str = ""  # where a permanent redirect at the first hop leads
    text: str | None = None


def location(error: urllib.error.HTTPError, url: str) -> str:
    return urllib.parse.urljoin(url, error.headers.get("Location", "")) if error.headers else ""


class Links:
    """Fetches outside pages politely: robots.txt, one request at a time to each host with a gap, a
    plain user agent, a timeout and a cap on size, through rolecrawl's guarded openers, which connect
    only to public addresses and take no proxy from the environment. It never sends a token."""

    def __init__(
        self,
        opener: Opener | None = None,
        robots_opener: Opener | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if opener is None or robots_opener is None:
            sys.path.insert(0, str(ROOT / "src"))
            # The project's own guarded openers (fetching checklist): public addresses only, no proxy.
            from rolecrawl.connections import NO_REDIRECT_OPENER
            from rolecrawl.sites import never_read
            from rolecrawl.web import OPENER

            opener = opener or (lambda r, t: NO_REDIRECT_OPENER.open(r, timeout=t))
            robots_opener = robots_opener or (lambda r, t: OPENER.open(r, timeout=t))
            self.never_read: Callable[[str], bool] = never_read
        else:
            self.never_read = lambda _url: False
        self._open, self._open_robots, self._sleep, self._clock = opener, robots_opener, sleep, clock
        self._lock = threading.Lock()
        self._hosts: dict[str, threading.Lock] = {}
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._gap: dict[str, float] = {}  # a host's Crawl-delay, when longer than LINK_GAP_SECONDS
        self._down: set[str] = set()  # hosts that failed every try: their other links are not fetched

    def _turn(self, host: str, request: urllib.request.Request, opener: Opener, size: int) -> tuple[int, bytes, str]:
        """One request, after the host's gap, while no other request to that host is open."""
        with self._lock:
            host_lock = self._hosts.setdefault(host, threading.Lock())
        with host_lock:
            gap = self._gap.get(host, LINK_GAP_SECONDS)
            wait = self._last.get(host, -gap) + gap - self._clock()
            if wait > 0:
                self._sleep(wait)
            try:
                with opener(request, TIMEOUT_SECONDS) as answer:
                    charset = answer.headers.get_content_charset() if answer.headers else None
                    return answer.status, answer.read(size + 1), known_charset(charset)
            finally:
                self._last[host] = self._clock()

    def allowed(self, url: str) -> bool | None:
        """Whether robots.txt lets the audit read the address; None when robots.txt was out of reach."""
        parts = urllib.parse.urlsplit(url)
        host = parts.netloc.lower()
        if host not in self._robots:
            robots = f"{parts.scheme}://{parts.netloc}/robots.txt"
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                _, body, charset = self._turn(host, self.request(robots), self._open_robots, ROBOTS_BYTES)
                parser.parse(body[:ROBOTS_BYTES].decode(charset, errors="replace").splitlines())  # type: ignore[union-attr]
            except urllib.error.HTTPError as e:
                if e.code >= 500:  # RFC 9309 2.3.1.4: unreachable, so assume complete disallow
                    parser = None
                else:  # 2.3.1.3: unavailable, so anything may be read
                    parser.parse([])  # type: ignore[union-attr]
            except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError):
                parser = None
            delay = parser.crawl_delay(ROBOTS_NAME) if parser else None
            if delay and float(delay) > LINK_GAP_SECONDS:
                self._gap[host] = float(delay)
            self._robots[host] = parser
        found = self._robots[host]
        return None if found is None else found.can_fetch(ROBOTS_NAME, url)

    @staticmethod
    def request(url: str) -> urllib.request.Request:
        return urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - http or https only

    def fetch(self, url: str, want_text: bool = False) -> Fetched:
        """What one address gives, following temporary redirects and noting a permanent one."""
        result = Fetched()
        for hop in range(REDIRECTS + 1):
            try:
                outcome = self._one(url, want_text)
            except ValueError:  # a redirect to an address that cannot be read, such as https://[x
                return Fetched(unchecked="redirected to an address that is not valid", moved_to=result.moved_to)
            if isinstance(outcome, Fetched):
                outcome.moved_to = result.moved_to
                return outcome
            code_, new = outcome
            if hop == 0 and code_ in MOVED and not same_address(url, new):
                result.moved_to = new
            url = new
        result.unchecked = f"more than {REDIRECTS} redirects"
        return result

    def _refused(self, url: str) -> Fetched | None:
        """Why the audit may not read the address, or None when it may."""
        if not re.match(r"https?://", url) or self.never_read(url):
            return Fetched(unchecked="a site rolecrawl never reads, or not http or https")
        if urllib.parse.urlsplit(url).netloc.lower() in self._down:
            return Fetched(unchecked="its site failed every try on an earlier link")
        allowed = self.allowed(url)
        if allowed is None:
            return Fetched(unchecked="its robots.txt was out of reach")
        if self._gap.get(urllib.parse.urlsplit(url).netloc.lower(), 0) > MAX_CRAWL_DELAY:
            return Fetched(unchecked=f"its robots.txt asks for more than {MAX_CRAWL_DELAY} seconds between requests")
        return None if allowed else Fetched(unchecked="its robots.txt disallows it")

    def _one(self, url: str, want_text: bool) -> Fetched | tuple[int, str]:
        """One address after robots.txt and the tries: a result, or a redirect's status and target."""
        refused = self._refused(url)
        if refused:
            return refused
        host = urllib.parse.urlsplit(url).netloc.lower()
        for attempt in range(1, TRIES + 1):
            try:
                _, body, charset = self._turn(host, self.request(url), self._open, LINK_BYTES)
            except urllib.error.HTTPError as e:
                if 300 <= e.code < 400 and location(e, url):
                    return e.code, location(e, url)
                if e.code in BROKEN:
                    return Fetched(broken=f"answered {e.code}")
                if e.code < 500:
                    return Fetched(unchecked=f"answered {e.code}")
                if attempt == TRIES:
                    self._down.add(host)
                    return Fetched(unchecked=f"answered {e.code}")
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                failed = connection_failure(e, attempt)
                if failed and failed.unchecked:
                    self._down.add(host)
                if failed:
                    return failed
            else:
                if not want_text:
                    return Fetched()
                if len(body) > LINK_BYTES:
                    return Fetched(unchecked=f"is over {LINK_BYTES} bytes, so its quotations were not compared")
                return Fetched(text=body.decode(charset, errors="replace"))
            self._sleep(LINK_RETRY_SECONDS)
        return Fetched(unchecked="failed")  # never reached: the last try returns


def same_address(url: str, new: str) -> bool:
    """Whether a redirect leads to the same page: the same address, or one with only a query added,
    as Microsoft's documentation adds `?view=` for the current version. A link to it would move again."""
    before, after = urllib.parse.urlsplit(url), urllib.parse.urlsplit(new)
    same = (before.scheme, before.netloc, before.path) == (after.scheme, after.netloc, after.path)
    return same and (before.query == after.query or not before.query)


def connection_failure(error: Exception, attempt: int) -> Fetched | None:
    """What a failure to connect means, or None to try again.

    A name that does not resolve, a certificate that fails and a refused connection are findings. Anything
    else, such as a timeout, a reset or a name server that is busy (EAI_AGAIN), is tried again, then listed."""
    reason = getattr(error, "reason", error)
    # an UnreachedError, from connections.connect_public, wraps it
    reason = getattr(reason, "__cause__", None) or reason
    if isinstance(reason, socket.gaierror) and reason.errno != socket.EAI_AGAIN:
        return Fetched(broken="has a name that does not resolve")
    if isinstance(reason, ssl.SSLCertVerificationError):
        return Fetched(broken="has a certificate that failed to verify")
    if isinstance(reason, ConnectionRefusedError):
        return Fetched(broken="refused the connection")
    return Fetched(unchecked=f"failed {TRIES} times: {type(reason).__name__}") if attempt == TRIES else None


def known_charset(name: str | None) -> str:
    """A charset a page names, if Python knows it, else UTF-8: a site can name anything."""
    try:
        return codecs.lookup(name).name if name else "utf-8"
    except LookupError:
        return "utf-8"


def check_links(ctx: Context) -> list[Finding]:
    """Every outside link resolves, and every quotation is in its source's words."""
    where: dict[str, list[str]] = {}
    for path in pages(ctx.root):
        for number, url in links_in(path):
            where.setdefault(url, []).append(f"{path.relative_to(ctx.root)}:{number}")
    quotes = [q for path in quoted_pages(ctx.root) for q in quotations_in(path, ctx.root)]
    sources = {q.source for q in quotes}
    by_host: dict[str, list[str]] = {}
    for url in sorted(where.keys() | sources):
        by_host.setdefault(urllib.parse.urlsplit(url).netloc.lower(), []).append(url)
    web = ctx.links or Links()
    results: dict[str, Fetched] = {}

    def host_links(urls: list[str]) -> None:
        for url in urls:
            results[url] = web.fetch(url, want_text=url in sources)

    with ThreadPoolExecutor(max_workers=LINK_HOSTS_AT_ONCE) as pool:
        list(pool.map(host_links, by_host.values()))
    return link_findings(ctx, where, results) + quote_findings(ctx, quotes, results)


def link_findings(ctx: Context, where: dict[str, list[str]], results: dict[str, Fetched]) -> list[Finding]:
    found = []
    for url in sorted(where):
        result, seen = results[url], code(", ".join(where[url][:3]) + (" and more" if len(where[url]) > 3 else ""))
        if result.broken:
            found.append(Finding(key("link", url), f"{code(url)} {result.broken}, in {seen}. Fix or replace the link."))
        if result.moved_to:
            found.append(
                Finding(
                    key("link-moved", url),
                    f"{code(url)} has moved for good to {code(result.moved_to)}, in {seen}. Link the new address.",
                )
            )
        if result.unchecked:
            ctx.unchecked.append(f"{url}: {result.unchecked}")
    return found


def quote_findings(ctx: Context, quotes: list[Quotation], results: dict[str, Fetched]) -> list[Finding]:
    found = []
    for q in quotes:
        text = results[q.source].text
        if text is None:
            ctx.unchecked.append(f"the quotation on {q.page}:{q.line}: {q.source} gave no page to compare")
            continue
        source = normalise(text)
        for part in (normalise(p) for p in ELLIPSIS.split(q.words)):
            if part and part not in source:
                found.append(
                    Finding(
                        key("quote", q.page, q.source, part[:60]),
                        f"In {code(q.page)}, line {q.line}, the quotation {code(part)} is not in {code(q.source)}. "
                        "Fix the quotation to the source's words, or report a source that no longer says it.",
                    )
                )
    return found


@audit(
    "links",
    "Audit: links and sources",
    "41 7 2 * *",
    "Every outside link in the written pages, and every quotation in the development pages against its source.",
)
def links(ctx: Context) -> list[Finding]:
    return check_links(ctx)


# The platforms audit

BOARDS_A_DAY = 6  # job boards read on each platform
# A platform whose companies each choose whether to let readers in: about half of them do, so more are asked.
MORE_A_DAY = {"pinpoint": 15}
# Platforms that turn every automated reader away. The guides say so, and an audit says when one lets readers in again.
CLOSED = ("smartrecruiters",)
# Platforms that turn away GitHub's network, and not every person's own: listed, not a finding.
REFUSES_GITHUB = ("workday",)
CHANGED = ("not there", "an answer rolecrawl cannot read")  # the reasons that no refusal explains (web.Refusal)
# Public careers pages, for the platforms that the registry lists none of, or few. HiBob has only these.
MORE_BOARDS = {"hibob": ("save-my-exams", "proveai"), "breezy": ("breezy", "testlio", "modus-create")}
# What an advert should have besides its title and link. A run leaves out one without those, and counts it (left_out).
ADVERT_PARTS = ("loc", "date", "text")
NEVER_GIVEN = {"pinpoint": ("date",), "breezy": ("text",)}  # a reader leaves these out, as the platform does
MOSTLY = 0.5  # a part that fewer of a job board's adverts have is a part that it no longer gives


@dataclass
class Reading:
    """What one reading of the job boards and feeds gave, as `collect.collect` returns it."""

    adverts: list[dict[str, Any]]
    health: dict[str, dict[str, Any]]  # by source, such as "ashby:acme"
    platforms: tuple[str, ...]
    feeds: tuple[str, ...]
    registry: str = ""  # why the registry of companies could not be read, or what it no longer lists


def of_the_day(boards: list[str], day: str, count: int) -> list[str]:
    """Other job boards each day, so no company is asked daily, and the same ones when an audit is run again."""
    return sorted(set(boards), key=lambda b: hashlib.sha256(f"{day} {b}".encode()).digest())[:count]


def boards_to_ask(listed: list[dict[str, str]], platforms: Iterable[str], day: str) -> list[dict[str, str]]:
    """The day's job boards on each platform, from those `listed` and MORE_BOARDS."""
    return [
        {"ats": platform, "slug": slug}
        for platform in platforms
        for slug in of_the_day(
            [*MORE_BOARDS.get(platform, ()), *(r["slug"] for r in listed if r["ats"] == platform)],
            day,
            MORE_A_DAY.get(platform, BOARDS_A_DAY),
        )
    ]


class OneLine(logging.Formatter):
    """Each message as one line. A redirect can put a line break in a site's name, and GitHub obeys a line of "::"."""

    def format(self, record: logging.LogRecord) -> str:
        return f"log: {clean(super().format(record))}"


def known_boards() -> tuple[list[dict[str, str]], str]:
    """The registry's job boards, and "". When it fails or has lost a platform: the shipped list's too, and why."""
    from rolecrawl import discover, job_boards

    try:
        listed = discover.registry()
    except SystemExit as e:
        return job_boards.load_companies(), str(e.code)
    if gone := set(discover.TYPES) - {row["ats"] for row in listed}:
        return [*listed, *job_boards.load_companies()], f"it lists no job board on {', '.join(sorted(gone))}"
    return listed, ""


def read_for_real(ctx: Context) -> Reading:
    """Read the day's job boards and every feed as a run does, in a home of its own, with the tests' made-up person."""
    with tempfile.TemporaryDirectory(prefix="rolecrawl-audit-") as home:
        for name in [*SECRETS, *(n for n in os.environ if n.startswith("ROLECRAWL_"))]:
            os.environ.pop(name, None)  # git and the readers need no token, and no folder or setting of a person's own
        os.environ.update(
            {f"XDG_{kind}_HOME": f"{home}/{kind.lower()}" for kind in ("CONFIG", "DATA", "STATE", "CACHE")}
        )
        os.environ.update({"ROLECRAWL_CONFIG": str(ctx.root / "tests" / "config.toml"), "ROLECRAWL_NO_AI": "1"})
        sys.path.insert(0, str(ctx.root / "src"))
        from rolecrawl import ats, collect, job_feeds, web

        log = logging.StreamHandler()
        log.setFormatter(OneLine())
        logging.getLogger().addHandler(log)
        listed, failed = known_boards()
        boards = boards_to_ask(listed, ats.READERS, ctx.now.strftime("%Y-%m-%d"))
        with mock.patch.object(collect, "load_companies", return_value=boards):
            adverts, health = collect.collect()
        web.save_robots()  # now, while its folder is there
        if offline := collect.network_fault(adverts, health):
            raise AuditError(str(offline))
        return Reading(adverts, health, tuple(ats.READERS), job_feeds.JOB_FEEDS, failed)


def check_platforms(ctx: Context) -> list[Finding]:
    """Every platform and feed still gives adverts that rolecrawl can read, or is known to turn readers away."""
    reading = ctx.read(ctx)
    found = []
    if reading.registry:
        found.append(
            Finding(
                key("registry"),
                f"The registry of companies could not be read whole: {code(reading.registry)}. A search for new "
                "companies misses them until it can. Check `REPO` and `TYPES` in `src/rolecrawl/discover.py`.",
            )
        )
    for platform in reading.platforms:
        found += platform_findings(ctx, reading, platform)
    for feed in reading.feeds:
        parts = {n: h for n, h in reading.health.items() if n.split(":")[0] == feed}
        lost = sum(h.get("left_out") or 0 for h in parts.values())
        total = {"left_out": lost, "usable": sum(map(whole, parts.values()))}
        ctx.said.append(f"{feed}: {whole(total):,} adverts ({in_counts(parts)})")
        if mostly_left_out(total):
            found.append(left_out_finding("feed-left-out", feed, parts, code("src/rolecrawl/job_feeds.py")))
        elif not whole(total):
            found.append(
                Finding(
                    key("feed", feed),
                    f"The job feed {code(feed)} gave no advert: {in_counts(parts)}. Compare its answer with its reader "
                    "in `src/rolecrawl/job_feeds.py`, and its terms with `docs/data-sources.md`.",
                )
            )
    return found


def reader(platform: str) -> str:
    """The file that reads the job boards of a platform."""
    return code(f"src/rolecrawl/ats_{platform}.py")


def whole(health: dict[str, Any]) -> int:
    """How many adverts of a source a run can use: those with a title and a link, in a form its reader knows."""
    return int(health.get("usable", health.get("count")) or 0)


def mostly_left_out(health: dict[str, Any]) -> bool:
    """Whether a run leaves out most of a source's adverts, as it does when a title or a link changes its name."""
    lost = health.get("left_out") or 0
    return bool(lost) and lost >= MOSTLY * (whole(health) + lost)


def left_out_finding(kind: str, name: str, health: dict[str, dict[str, Any]], read_in: str) -> Finding:
    return Finding(
        key(kind, name),
        f"Most adverts on {code(name)} are left out: {in_counts(health)}. Their title or link is gone, or a part has "
        f"a new form. Compare an answer with its reader in {read_in}.",
    )


def in_counts(health: dict[str, dict[str, Any]]) -> str:
    """How its sources answered, in words: "2 of 6 answered with no advert, 4 of 6 no answer"."""
    said = Counter(
        "answered with adverts it could not read"
        if mostly_left_out(h)
        else f"answered in part, then {h['why']}"
        if whole(h) and h.get("why")
        else "answered with adverts"
        if whole(h)
        else "answered with no advert"
        if h.get("ok")
        else str(h.get("why") or "an answer rolecrawl cannot read")
        for h in health.values()
    )
    return ", ".join(f"{n} of {len(health)} {code(what)}" for what, n in said.most_common()) or "none was asked"


def platform_findings(ctx: Context, reading: Reading, platform: str) -> list[Finding]:
    """What is wrong with one platform's job boards."""
    adverts = [a for a in reading.adverts if a.get("src") == platform]
    boards = {n: h for n, h in reading.health.items() if n.split(":")[0] == platform}
    ctx.said.append(f"{platform}: {len(adverts):,} adverts, {len(boards)} job boards ({in_counts(boards)})")
    if platform in CLOSED:
        if not any(h.get("ok") or h.get("count") for h in boards.values()):
            return []
        then = "Take it out of `CLOSED` in `scripts/audit.py`, and correct the guides that say it cannot be read."
        return [Finding(key("platform-open", platform), f"{code(platform)} lets readers in again. {then}")]
    if unchecked := why_unchecked(platform, adverts, boards):
        ctx.unchecked.append(f"{platform}: {unchecked} ({in_counts(boards)})")
        return []
    gave = [h for h in boards.values() if whole(h) or h.get("left_out")]
    if most_boards(sum(map(mostly_left_out, gave)), len(gave)):
        return [left_out_finding("platform-left-out", platform, boards, reader(platform))]
    cut = sum(bool(whole(h) and h.get("why")) for h in boards.values())
    if platform not in REFUSES_GITHUB and most_boards(cut, len(boards)):
        return [
            Finding(
                key("platform-cut", platform),
                f"Most job boards on {code(platform)} stop before every advert is read: {in_counts(boards)}. Its reader "
                f"in {reader(platform)} asks for something more after the first answer. Compare that answer.",
            )
        ]
    if not adverts:
        return [
            Finding(
                key("platform", platform),
                f"No advert could be read on {code(platform)}: {in_counts(boards)}. Every user is missing its adverts, "
                "unless it refuses this network alone. Read one of its job boards from another, such as your own "
                f"machine's. Then fix its reader in {reader(platform)}, or add it to `CLOSED` or "
                "`REFUSES_GITHUB` in `scripts/audit.py`.",
            )
        ]
    return parts_lost(platform, adverts)


def why_unchecked(platform: str, adverts: list[dict[str, Any]], boards: dict[str, dict[str, Any]]) -> str:
    """Why a platform with no advert says nothing about its reader, or "" when it does."""
    if not boards:
        return "none of its job boards is known, as the registry could not be read whole"
    if adverts or any(h.get("left_out") for h in boards.values()):
        return ""
    if platform in REFUSES_GITHUB and 2 * sum(h.get("why") in CHANGED for h in boards.values()) <= len(boards):
        return "it can refuse GitHub's network, so read it from your own"
    if len(boards) < BOARDS_A_DAY and any(h.get("ok") for h in boards.values()):
        return "the few job boards known there have no advert now"
    return ""


def most_boards(lost: int, of: int) -> bool:
    """Whether a fault is the platform's. One company can leave a part out, or have more adverts than the rest."""
    return lost >= 2 and lost > MOSTLY * of


def parts_lost(platform: str, adverts: list[dict[str, Any]]) -> list[Finding]:
    """The parts that most of a platform's job boards no longer give."""
    by_board: dict[str, list[dict[str, Any]]] = {}
    for a in adverts:
        by_board.setdefault(str(a.get("co")), []).append(a)
    found = []
    for part in ADVERT_PARTS:
        if part in NEVER_GIVEN.get(platform, ()):
            continue
        lost = sum(sum(bool(a.get(part)) for a in some) < MOSTLY * len(some) for some in by_board.values())
        if most_boards(lost, len(by_board)):
            found.append(
                Finding(
                    key("platform-part", platform, part),
                    f"Adverts on {code(platform)} have lost their {code(part)}: on {lost} of {len(by_board)} job "
                    f"boards, under half have one. Compare an answer with its reader in {reader(platform)}.",
                )
            )
    return found


@audit(
    "platforms",
    "Audit: job boards and feeds",
    "17 5 * * *",
    "A few real job boards on every platform, every job feed, and the registry of companies, read as a run does.",
)
def platforms(ctx: Context) -> list[Finding]:
    return check_platforms(ctx)


# The ratchets audit


def tool_output(argv: list[str]) -> tuple[int, str]:
    """A Python tool's exit code and what it printed, run from the clone without the job's token."""
    env = {k: v for k, v in os.environ.items() if k not in SECRETS}
    try:
        done = subprocess.run(
            [sys.executable, "-m", *argv],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TESTS_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise AuditError(f"{argv[0]} ran over {TESTS_SECONDS} seconds") from e
    return done.returncode, done.stdout


def ruff_worst(ctx: Context, option: str, value: int) -> list[tuple[int, str]]:
    """Each function over `value` for one limit, by Ruff, with how far over it is: (count, module.function)."""
    table, rule = LIMITS[option]
    argv = ["ruff", "check", "--no-cache", "--output-format", "json", "--select", rule]
    code_, out = ctx.output([*argv, "--config", f"lint.{table}.{option} = {value}", "."])
    if code_ not in (0, 1):
        raise AuditError(f"Ruff stopped with {code_} for {option}")
    worst = []
    for item in json.loads(out or "[]"):
        count = RUFF_COUNT.search(str(item.get("message")))
        if count:
            worst.append(
                (int(count[1]), function_at(ctx.root, str(item.get("filename")), int(item["location"]["row"])))
            )
    if code_ == 1 and not worst:  # a missing Ruff exits 1 too, and names no function
        raise AuditError(f"Ruff exited 1 for {option} and named no function")
    return worst


def function_at(root: Path, filename: str, row: int) -> str:
    """module.function for the definition on a line Ruff names, by its path from the clone or in full."""
    path = root / filename
    lines = path.read_text(encoding="utf-8").splitlines()
    name = re.search(r"def (\w+)", lines[row - 1] if 0 < row <= len(lines) else "")
    return f"{path.stem}.{name[1] if name else '?'}"


def check_limits(ctx: Context) -> list[Finding]:
    """Each Ruff limit is the worst function's value: one lower fails."""
    limits = tomllib.loads((ctx.root / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]
    found = []
    for option, (table, _) in LIMITS.items():
        limit = int(limits[table][option])
        if ruff_worst(ctx, option, limit - 1):
            continue
        worst = ruff_worst(ctx, option, 0)
        if not worst:
            raise AuditError(f"Ruff found no function to measure {option} on")
        lowest = max(count for count, _ in worst)
        names = ", ".join(sorted({name for count, name in worst if count == lowest}))
        found.append(
            Finding(
                key("ruff", option, lowest),
                f"`{option}` is {limit}, but the worst function, {code(names)}, is at {lowest}. "
                f"Lower it to {lowest} in pyproject.toml, and name that function in the comment above it.",
            )
        )
    return found


def check_coverage(ctx: Context) -> list[Finding]:
    """The coverage floor is within COVERAGE_OVER points of the total."""
    floor = tomllib.loads((ctx.root / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["coverage"]["report"]
    code_, _ = ctx.output(["coverage", "run", "-m", "unittest"])
    if code_ != 0:
        raise AuditError("the tests failed under coverage, so the total means nothing")
    code_, out = ctx.output(["coverage", "report", "--format=total", "--fail-under=0"])  # the total, whatever it is
    total = re.fullmatch(r"\s*(\d+)(?:\.\d+)?\s*", out)
    if code_ != 0 or not total:
        raise AuditError("coverage report gave no total")
    if int(total[1]) - int(floor["fail_under"]) < COVERAGE_OVER:
        return []
    return [
        Finding(
            key("coverage", total[1]),
            f"Coverage is {int(total[1])}%, over the floor of {int(floor['fail_under'])}%. "
            f"Raise `fail_under` in pyproject.toml to {int(total[1]) - COVERAGE_MARGIN}.",
        )
    ]


@audit(
    "ratchets",
    "Audit: ratchets",
    "47 7 2 * *",
    "Ruff's complexity limits that can come down, and a coverage floor that can go up.",
)
def ratchets(ctx: Context) -> list[Finding]:
    return check_limits(ctx) + check_coverage(ctx)


# The quarterly review


def quarter(now: datetime) -> str:
    """The quarter a day is in, as the review's title names it: 2027 Q1."""
    return f"{now.year} Q{(now.month - 1) // 3 + 1}"


def open_review(ctx: Context) -> list[str]:
    """Open this quarter's review issue, unless one exists, open or closed. It never edits or closes one."""
    path = f"/repos/{ctx.repo}/issues"
    reviews = [i for i in ctx.gh.get_all(path, labels=LABEL["name"], state="all") if ours(i, "quarterly", ctx.owner)]
    this = quarter(ctx.now)
    same = [i for i in reviews if this in QUARTER_LINE.findall(i.get("body") or "")]
    if same:
        return [f"The review for {this} is #{int(same[0]['number'])}: nothing to do."]
    previous = max(reviews, key=lambda i: int(i["number"]), default=None)
    opened = DAY.match(str(previous.get("created_at", ""))) if previous else None
    template = (ctx.root / REVIEW_BODY.relative_to(ROOT)).read_text(encoding="utf-8")
    if LAST_REVIEW not in template:
        raise AuditError(f"{REVIEW_BODY.name} has no {LAST_REVIEW} to fill in")
    lines = [
        marker("quarterly"),
        f"<!-- quarter: {this} -->",
        template.replace(LAST_REVIEW, opened[0] if opened else "none"),
    ]
    if previous and previous.get("state") == "open":
        lines.append(f"The previous review, #{int(previous['number'])}, is still open.\n")
    ensure_label(ctx)
    made = ctx.gh.post(
        path,
        {
            "title": f"Quarterly review, {this}",
            "body": "\n".join(lines),
            "labels": [LABEL["name"]],
            "assignees": [ctx.owner],
        },
    )
    if isinstance(ctx.gh, DryRun):
        return [f"Would open: Quarterly review, {this}."]
    return [f"Opened #{int(made['number'])}: Quarterly review, {this}."]


@audit(
    "quarterly",
    "Quarterly review",
    "53 7 3 1,4,7,10 *",
    "Open this quarter's review issue, for what needs a reader, unless one is open or closed already.",
    review=True,
)
def quarterly(_ctx: Context) -> list[Finding]:
    return []  # it opens a review issue (open_review), and finds nothing itself


# The rolling issue


def marker(name: str) -> str:
    return f"<!-- audit: {name} -->"


def keys_in(body: str) -> set[str]:
    """The keys of the findings an issue's body lists, whether or not someone ticked their boxes."""
    return set(KEY_LINE.findall(body or ""))


def ours(issue: dict[str, Any], name: str, owner: str) -> bool:
    """An issue this audit opened: its marker first in the body, by the workflow or the repository's owner, not a pull request."""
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
    """Bring the audit's issue up to date with this run (releases-and-ci.md, Scheduled audits), and say what changed."""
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
        if spec.image_refs_option:
            one.add_argument(
                "--image-refs", action="store_true", help="print each image and platform by digest, for Trivy, and stop"
            )
    return parser.parse_args(argv)


def run(args: argparse.Namespace, gh: Client, repo: str, now: datetime, out: Callable[[str], None]) -> int:
    spec = AUDITS[args.audit]
    admin = bool(getattr(args, "admin", False))
    if args.issue and admin:
        raise AuditError("--admin prints only: the weekly issue holds what the workflow's token can read")
    if args.issue and not args.dry_run and not gh.token:
        raise AuditError("--issue needs GITHUB_TOKEN; add --dry-run to see what it would do")
    ctx = Context(repo, DryRun(gh, out) if args.dry_run else gh, now, admin=admin)
    if spec.review:
        # By hand without --issue, it says what it would open and writes nothing.
        reviewing = ctx if args.issue else Context(repo, DryRun(gh, out), now)
        for line in open_review(reviewing):
            out(line)
        return 0
    if getattr(args, "image_refs", False):
        # Lines of name=ghcr.io/<repository>@sha256:<hex> for $GITHUB_OUTPUT; each digest was checked.
        for name, ref in image_refs(ctx)[0].items():
            out(f"{name}={ref}")
        return 0
    findings = spec.check(ctx)
    for said in ctx.said:
        out(said)
    for skipped in ctx.skipped:
        out(f"Skipped: {skipped}.")
    for unchecked in ctx.unchecked:
        out(f"Could not check {unchecked}.")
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
