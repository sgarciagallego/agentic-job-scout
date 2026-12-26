"""Tests for scripts/audit.py: the repository audit's rules, and the rolling issue each audit keeps.

GitHub is faked: FakeGitHub answers from a table and records every call, so no test uses the network.
"""

from __future__ import annotations

import copy
import email.message
import importlib.util
import io
import itertools
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import tomllib
import unittest
import urllib.error
from collections import Counter
from collections.abc import Callable
from contextlib import redirect_stderr
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock

from rolecrawl import connections, files, job_boards, job_feeds, web

from .support import SAVED, platform_board, saved_answers, section


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("audit", files.ROOT / "scripts" / "audit.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # a dataclass looks its module up while it is defined
    spec.loader.exec_module(module)
    return module


audit = load()
REPO = "owner/rolecrawl"
R = f"/repos/{REPO}"
NOW = datetime(2026, 12, 28, 7, 23, tzinfo=UTC)
SPEC = audit.AUDITS["repository"]


def ago(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat().replace("+00:00", "Z")


def run(run_id: int, conclusion: str | None, days: float, status: str = "completed") -> dict[str, Any]:
    return {"id": run_id, "status": status, "conclusion": conclusion, "created_at": ago(days)}


MAC = "Tests on macos-latest"


def job(
    name: str, conclusion: str | None, started: bool = True, minutes: float = 2, attempt: int = 1
) -> dict[str, Any]:
    """A job as GitHub lists it. One that never had a machine has no steps, as in the runs GitHub cancelled itself."""
    steps = [{"name": "Set up job", "status": "completed", "conclusion": "success"}] if started else []
    return {
        "name": name,
        "conclusion": conclusion,
        "run_attempt": attempt,
        "steps": steps,
        "started_at": ago(1),
        "completed_at": ago(1 - minutes / (24 * 60)) if conclusion else None,
    }


def a_mac(ended: str | None = "success", started: bool = True, minutes: float = 2) -> dict[str, Any]:
    """The jobs of a run whose tests on macOS ended so."""
    return {"jobs": [job("Lint and types", "success"), job(MAC, ended, started, minutes)]}


def main_ruleset() -> dict[str, Any]:
    return {
        "id": 1,
        "name": "Protect main",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {
                "type": "pull_request",
                "parameters": {"required_approving_review_count": 0, "allowed_merge_methods": ["squash"]},
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": True,
                    "required_status_checks": [{"context": c} for c in audit.required_checks()],
                },
            },
        ],
    }


def tag_ruleset() -> dict[str, Any]:
    return {
        "id": 2,
        "name": "Protect release tags",
        "target": "tag",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["refs/tags/v*"], "exclude": []}},
        "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}, {"type": "update"}],
    }


def clean() -> dict[str, Any]:
    """GitHub's and Scorecard's answers for a repository that keeps every rule."""
    return {
        f"{R}/rulesets": [{"id": 1, "name": "Protect main"}, {"id": 2, "name": "Protect release tags"}],
        f"{R}/rulesets/1": main_ruleset(),
        f"{R}/rulesets/2": tag_ruleset(),
        f"{R}/private-vulnerability-reporting": {"enabled": True},
        f"{R}/actions/workflows": {
            "workflows": [
                {"id": 7, "name": "CI", "path": ".github/workflows/ci.yml", "state": "active"},
                {
                    "id": 8,
                    "name": "Dependabot Updates",
                    "path": "dynamic/dependabot/dependabot-updates",
                    "state": "active",
                },
            ]
        },
        f"{R}/actions/workflows/ci.yml/runs": {"workflow_runs": [run(11, "success", 5)]},
        f"{R}/actions/runs/11/jobs": a_mac(),
        f"{R}/actions/workflows/codeql.yml/runs": {"workflow_runs": [run(12, "success", 6)]},
        f"{R}/actions/workflows/scorecard.yml/runs": {"workflow_runs": [run(13, "success", 7)]},
        f"{R}/actions/workflows/audit.yml/runs": {"workflow_runs": [run(40, "success", 7)]},
        f"{R}/actions/runs/40/jobs": {"jobs": [{"name": "Repository audit", "conclusion": "success"}]},
        f"{R}/code-scanning/alerts": [],
        f"{audit.SCORECARD_API}/{REPO}": {
            "checks": [{"name": n, "score": s} for n, s in audit.SCORECARD_FLOORS.items()]
        },
        f"{R}/pulls": [],
    }


class FakeGitHub:
    """GitHub, answered from a table, with issues, comments and labels kept as GitHub keeps them."""

    def __init__(self, answers: dict[str, Any] | None = None, token: bool = True) -> None:
        self.answers = answers if answers is not None else clean()
        self.token = token
        self.calls: list[tuple[str, str, Any]] = []
        self.issues: list[dict[str, Any]] = []
        self.comments: dict[int, list[str]] = {}
        self.labels = {"audit"}

    def issue(
        self, number: int, body: str, state: str = "open", login: str = audit.BOT, title: str = SPEC.title
    ) -> dict[str, Any]:
        made = {"number": number, "title": title, "body": body, "state": state, "user": {"login": login}}
        made["created_at"] = ago(0)
        self.issues.append(made)
        return made

    def get(self, path: str, **params: object) -> Any:
        self.calls.append(("GET", path, params))
        if path == f"{R}/issues":
            assert params["labels"] == "audit"
            found = [i for i in self.issues if params["state"] in (i["state"], "all")]
            return copy.deepcopy(sorted(found, key=lambda i: -i["number"]))
        if path.startswith(f"{R}/labels/"):
            if path.rsplit("/", 1)[1] not in self.labels:
                raise audit.NotFoundError(f"GET {path} answered 404")
            return {"name": "audit"}
        answer = self.answers[path]
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

    def get_all(self, path: str, key: str | None = None, **params: object) -> list[Any]:
        answer = self.get(path, **params)
        found = list(answer[key] if key else answer)
        if key == "jobs" and params.get("filter") != "all":  # GitHub then gives those of the last try alone
            last = max((j.get("run_attempt", 1) for j in found), default=1)
            return [j for j in found if j.get("run_attempt", 1) == last]
        return found

    def outside(self, url: str, headers: dict[str, str] | None = None, *, text: bool = False) -> Any:
        self.calls.append(("OUTSIDE", url, headers))
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, str) == text, f"{url} asked for {'text' if text else 'JSON'}"
        return copy.deepcopy(answer)

    def post(self, path: str, body: dict[str, Any]) -> Any:
        self.calls.append(("POST", path, body))
        if path == f"{R}/labels":
            self.labels.add(body["name"])
            return body
        if path == f"{R}/issues":
            number = max((i["number"] for i in self.issues), default=0) + 1
            made = self.issue(number, body["body"], title=body["title"])
            made.update(assignees=body["assignees"], labels=body["labels"])
            return made
        number = int(path.split("/")[-2])
        self.comments.setdefault(number, []).append(body["body"])
        return {"id": 1}

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        self.calls.append(("PATCH", path, body))
        issue = next(i for i in self.issues if i["number"] == int(path.rsplit("/", 1)[1]))
        issue.update(body)
        return issue

    def writes(self) -> list[tuple[str, str, Any]]:
        return [c for c in self.calls if c[0] in ("POST", "PATCH")]


def context(gh: FakeGitHub, admin: bool = False) -> Any:
    return audit.Context(REPO, gh, NOW, admin=admin)


def findings(answers: dict[str, Any], token: bool = True) -> dict[str, str]:
    """Each finding's key and text, for a repository that answers so."""
    return {f.key: f.text for f in audit.repository(context(FakeGitHub(answers, token)))}


def without_code(line: str) -> str:
    """A line of Markdown with its code spans taken out: what is left can link or mention."""
    return re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)


class RepositoryAudit(unittest.TestCase):
    """What the repository audit finds (releases-and-ci.md, What counts as a finding), shown with a planted fault."""

    def test_a_repository_that_keeps_every_rule_has_no_findings(self) -> None:
        self.assertEqual(findings(clean()), {})

    def test_the_required_checks_are_the_jobs_of_ci_and_change_rules_but_for_macos(self) -> None:
        self.assertEqual(
            audit.required_checks(),
            [
                "Lint and types",
                "Tests on Python 3.12",
                "Tests on Python 3.13",
                "Tests on Python 3.14",
                "Tests on Python 3.15",
                "Tests on windows-latest, Python 3.12",
                "Tests on windows-latest, Python 3.15",
                "Install the wheel",
                "Install the wheel on Windows",
                "Hashed requirements",
                "Commit messages",
                "What the change owes",
            ],
        )

    def test_a_ruleset_missing_what_the_change_owes_is_a_finding(self) -> None:
        answers = clean()
        checks = answers[f"{R}/rulesets/1"]["rules"][3]["parameters"]["required_status_checks"]
        checks.remove({"context": "What the change owes"})
        found = findings(answers)
        self.assertEqual(list(found), ["ruleset:required:What%20the%20change%20owes"])
        self.assertIn("`What the change owes`", found["ruleset:required:What%20the%20change%20owes"])

    def test_a_required_check_no_job_reports_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{R}/rulesets/1"]["rules"][3]["parameters"]["required_status_checks"].append({"context": "Old job"})
        self.assertEqual(list(findings(answers)), ["ruleset:extra:Old%20job"])

    def test_every_optional_check_is_a_job_of_ci(self) -> None:
        ci = audit.job_names((files.ROOT / ".github" / "workflows" / audit.CI).read_text(encoding="utf-8"))
        self.assertEqual([name for name in ci if audit.is_optional(name)], [MAC])
        for start in audit.OPTIONAL_CHECKS:
            with self.subTest(start):
                self.assertTrue([name for name in ci if name.startswith(start)], "no job of ci.yml has this name")

    def test_a_macos_check_that_is_required_again_is_a_finding_that_says_it_is_optional(self) -> None:
        answers = clean()
        answers[f"{R}/rulesets/1"]["rules"][3]["parameters"]["required_status_checks"].append({"context": MAC})
        found = findings(answers)
        self.assertEqual(list(found), ["ruleset:optional:Tests%20on%20macos-latest"])
        self.assertIn("optional", *found.values())
        self.assertNotIn("no job", *found.values())

    def test_a_windows_check_that_is_no_longer_required_is_a_finding(self) -> None:
        answers = clean()
        windows = {"context": "Tests on windows-latest, Python 3.12"}
        answers[f"{R}/rulesets/1"]["rules"][3]["parameters"]["required_status_checks"].remove(windows)
        self.assertEqual(list(findings(answers)), ["ruleset:required:Tests%20on%20windows-latest%2C%20Python%203.12"])

    def test_merges_other_than_squash_approvals_or_stale_branches_are_findings(self) -> None:
        answers = clean()
        rules = answers[f"{R}/rulesets/1"]["rules"]
        rules[2]["parameters"].update(allowed_merge_methods=["squash", "merge"], required_approving_review_count=1)
        rules[3]["parameters"]["strict_required_status_checks_policy"] = False
        self.assertEqual(sorted(findings(answers)), ["ruleset:approvals", "ruleset:merge", "ruleset:strict"])

    def test_an_inactive_ruleset_on_the_wrong_branch_without_a_rule_is_found(self) -> None:
        answers = clean()
        ruleset = answers[f"{R}/rulesets/1"]
        ruleset.update(enforcement="evaluate", conditions={"ref_name": {"include": ["refs/heads/dev"]}})
        ruleset["rules"] = [r for r in ruleset["rules"] if r["type"] != "non_fast_forward"]
        self.assertEqual(
            sorted(findings(answers)),
            [
                "ruleset:Protect%20main:inactive",
                "ruleset:Protect%20main:rule:non_fast_forward",
                "ruleset:Protect%20main:target",
            ],
        )

    def test_the_tag_ruleset_missing_or_without_its_update_rule_is_found(self) -> None:
        answers = clean()
        answers[f"{R}/rulesets/2"]["rules"].pop()
        self.assertEqual(list(findings(answers)), ["ruleset:Protect%20release%20tags:rule:update"])
        answers[f"{R}/rulesets"].pop()
        self.assertEqual(list(findings(answers)), ["ruleset:Protect%20release%20tags:missing"])

    def test_private_reporting_turned_off_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{R}/private-vulnerability-reporting"] = {"enabled": False}
        self.assertEqual(list(findings(answers)), ["private-reporting"])

    def test_a_workflow_disabled_for_inactivity_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows"]["workflows"][0]["state"] = "disabled_inactivity"
        found = findings(answers)
        self.assertEqual(list(found), ["workflow:.github/workflows/ci.yml"])
        self.assertIn("`disabled_inactivity`", found["workflow:.github/workflows/ci.yml"])
        self.assertIn("gh workflow enable 7", found["workflow:.github/workflows/ci.yml"])

    def test_a_deleted_workflow_whose_runs_remain_gives_no_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows"]["workflows"][0]["state"] = "deleted"
        self.assertEqual(findings(answers), {})

    def test_private_reporting_refused_with_the_token_is_read_without_it(self) -> None:
        answers = clean()
        answers[f"{R}/private-vulnerability-reporting"] = audit.RefusedError("403")
        answers[f"{audit.API}{R}/private-vulnerability-reporting"] = {"enabled": False}
        self.assertEqual(list(findings(answers)), ["private-reporting"])

    def test_a_failed_scheduled_run_is_a_finding_that_links_it(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows/codeql.yml/runs"] = {
            "workflow_runs": [run(21, "failure", 1), run(12, "success", 8)]
        }
        found = findings(answers)
        self.assertEqual(list(found), ["schedule:codeql.yml:failed"])
        self.assertIn(f"(https://github.com/{REPO}/actions/runs/21)", found["schedule:codeql.yml:failed"])

    def test_a_cancelled_scheduled_ci_run_gives_no_finding(self) -> None:
        answers = clean()
        runs = [run(22, "cancelled", 1), run(23, None, 0, status="in_progress"), run(11, "success", 8)]
        answers[f"{R}/actions/workflows/ci.yml/runs"] = {"workflow_runs": runs}
        answers[f"{R}/actions/runs/22/jobs"] = a_mac("cancelled")
        answers[f"{R}/actions/runs/23/jobs"] = a_mac(None)
        self.assertEqual(findings(answers), {})

    def ci_runs(self, *runs: tuple[dict[str, Any], dict[str, Any]]) -> dict[str, str]:
        """The findings when CI's runs on main are these, each with its jobs."""
        answers = clean()
        answers[f"{R}/actions/workflows/ci.yml/runs"] = {"workflow_runs": [made for made, _ in runs]}
        answers.update({f"{R}/actions/runs/{made['id']}/jobs": jobs for made, jobs in runs})
        return findings(answers)

    def test_a_ci_run_that_failed_only_for_want_of_a_mac_gives_no_finding(self) -> None:
        waited = (run(24, "failure", 1), a_mac("cancelled", started=False, minutes=15))
        self.assertEqual(self.ci_runs(waited, (run(11, "success", 8), a_mac())), {})

    def test_a_ci_run_that_failed_on_another_job_too_is_still_a_finding(self) -> None:
        jobs = a_mac("cancelled", started=False)
        jobs["jobs"][0]["conclusion"] = "failure"
        found = self.ci_runs((run(24, "failure", 1), jobs), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["schedule:ci.yml:failed"])

    def test_a_failed_ci_run_whose_jobs_say_nothing_is_still_a_finding(self) -> None:
        found = self.ci_runs((run(24, "startup_failure", 1), {"jobs": []}), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["schedule:ci.yml:failed"])

    def test_tests_that_fail_on_macos_are_one_finding_that_names_the_check_and_links_the_run(self) -> None:
        found = self.ci_runs((run(24, "failure", 1), a_mac("failure")), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])
        self.assertIn(f"`{MAC}`", *found.values())
        self.assertIn(f"(https://github.com/{REPO}/actions/runs/24)", *found.values())

    def test_a_macos_failure_stays_a_finding_while_later_runs_have_no_mac(self) -> None:
        waited = (run(25, "failure", 1), a_mac("cancelled", started=False))
        found = self.ci_runs(waited, (run(24, "failure", 4), a_mac("failure")), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_a_macos_failure_in_a_run_that_a_push_cancelled_is_a_finding(self) -> None:
        found = self.ci_runs((run(24, "cancelled", 1), a_mac("failure")), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_a_failure_on_the_older_python_counts_though_a_newer_push_then_stopped_the_job(self) -> None:
        stopped = a_mac("cancelled", minutes=4)
        stopped["jobs"][1]["steps"].append({"name": "Run the tests on Python 3.12", "conclusion": "failure"})
        found = self.ci_runs((run(24, "cancelled", 1), stopped), (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_a_macos_job_stopped_at_its_time_limit_is_a_finding_though_github_cancels_its_run(self) -> None:
        for ended in ("cancelled", "failure"):  # the run fails instead when another job of it failed
            with self.subTest(run=ended):
                hung = a_mac("cancelled", minutes=audit.OPTIONAL_MINUTES + 0.2)
                found = self.ci_runs((run(24, ended, 1), hung), (run(11, "success", 8), a_mac()))
                failed = "optional:Tests%20on%20macos-latest:failed"
                self.assertIn(failed, found)
                self.assertIn("`timed_out`", found[failed])

    def test_a_macos_job_that_a_newer_push_stopped_says_nothing(self) -> None:
        stopped = (run(24, "cancelled", 1), a_mac("cancelled", minutes=3))
        self.assertEqual(self.ci_runs(stopped, (run(11, "success", 8), a_mac())), {})
        found = self.ci_runs(stopped, (run(11, "failure", 8), a_mac("failure")))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_the_time_limit_is_the_one_ci_gives_the_macos_jobs(self) -> None:
        ci = (files.ROOT / ".github" / "workflows" / audit.CI).read_text(encoding="utf-8")
        limit = re.search(r"(?ms)^  test-macos:.*?^    timeout-minutes: (\d+)", ci)
        self.assertEqual(limit and int(limit[1]), audit.OPTIONAL_MINUTES)

    def steps(self, name: str) -> list[str]:
        """What stands above the steps of a job of ci.yml, and then each step, without the comments."""
        ci = (files.ROOT / ".github" / "workflows" / audit.CI).read_text(encoding="utf-8")
        ci = re.sub(r"(?m)^ *#.*\n| +# .*$", "", ci)
        found = re.search(rf"(?ms)^  {name}:\n.*?(?=^  [\w-]+:\n|\Z)", ci)
        assert found, f"ci.yml has no job {name}, whose steps this test reads: give it the job's new name"
        return re.split(r"(?m)^      - ", found[0])

    def limits(self, name: str) -> tuple[int, list[tuple[int, int, bool]]]:
        """Of a job that runs the tests: its own minutes, and what each step that runs them has.

        That is its minutes, the seconds of a process of tests, and whether one process runs the whole suite there.
        """
        top, *steps = self.steps(name)

        def limit(of: str, where: str) -> int:
            value = re.search(rf"(?m)^ *{of}: *[\"']?(\d+)\b", where)
            assert value, f"ci.yml: set {of} to a number in {name}, and for each of its steps that runs the tests"
            return int(value[1])

        watchdog = "ROLECRAWL_TEST_WATCHDOG"
        return limit("timeout-minutes", top), [
            (limit("timeout-minutes", step), limit(watchdog, step if watchdog in step else top), "-m unittest" in step)
            for step in steps
            if "run_tests.py" in step or "-m unittest" in step
        ]

    def test_the_tests_run_on_macos_on_the_pythons_they_run_on_for_windows(self) -> None:
        windows = re.search(r"python: \[(.*)\]", self.steps("test-windows")[0])
        assert windows, "ci.yml: test-windows has no list of Pythons"
        order = [found for step in self.steps("test-macos") if (found := re.search(r"python-version: (.+)", step))]
        self.assertEqual([found[1] for found in order], windows[1].split(", "))
        ran = [i for i, step in enumerate(self.steps("test-macos")) if "run_tests.py" in step]
        chosen = [i for i, step in enumerate(self.steps("test-macos")) if "python-version:" in step]
        self.assertEqual(sorted(ran + chosen), [chosen[0], ran[0], chosen[1], ran[1]], "each Python, then its tests")

    def test_a_failure_on_the_older_python_never_stops_the_newer_one(self) -> None:
        older, newer = (step for step in self.steps("test-macos") if "run_tests.py" in step)
        self.assertNotIn("if:", older)
        self.assertIn("if: ${{ !cancelled() && steps.newer.outcome == 'success' }}", newer)
        [chosen] = [step for step in self.steps("test-macos") if "id: newer" in step]
        self.assertIn("if: ${{ !cancelled() }}", chosen)

    def test_the_tests_on_a_slow_runner_have_time_to_end(self) -> None:
        # The limit is for one file of tests. The longest took 145 seconds with nothing beside it, and the same code
        # can take half as long again on one runner as on another. The whole suite in one process takes 5 to 7 minutes.
        for name in ("test", "test-windows", "test-macos"):
            for _, seconds, one_process in self.limits(name)[1]:
                least = 900 if one_process else 600
                with self.subTest(name, one_process=one_process):
                    self.assertGreaterEqual(
                        seconds,
                        least,
                        f"ci.yml: set ROLECRAWL_TEST_WATCHDOG to {least} or more in {name}, or a slow runner is stopped "
                        "though no test hangs",
                    )

    def test_a_test_that_hangs_is_named_well_before_ci_stops_the_step_or_the_job(self) -> None:
        for name in ("test", "test-windows", "test-macos"):
            minutes, steps = self.limits(name)
            with self.subTest(name):
                for step, seconds, one_process in steps:
                    self.assertGreaterEqual(
                        step * 60,
                        seconds + 180 if one_process else seconds * 2,
                        f"ci.yml: each step of {name} that runs the tests needs a timeout-minutes of twice "
                        "ROLECRAWL_TEST_WATCHDOG or more, so a file that starts last and hangs is still named. A step "
                        "that runs them in one process needs 3 minutes more than it",
                    )
                each = [step for step, _, _ in steps]
                self.assertGreaterEqual(
                    minutes,
                    (max(each) if name == "test" else sum(each)) + 3,  # each Python on Linux runs one of its steps
                    f"ci.yml: the timeout-minutes of {name} needs to be 3 minutes or more above those of its steps "
                    "that run the tests. For macOS, OPTIONAL_MINUTES in scripts/audit.py is the same number",
                )

    def test_a_macos_failure_shows_while_the_rest_of_its_run_is_still_queued(self) -> None:
        jobs = a_mac("failure")
        jobs["jobs"][0] = job("Lint and types", None)
        going = (run(24, None, 0, status="queued"), jobs)
        found = self.ci_runs(going, (run(11, "success", 8), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_a_macos_job_still_running_is_no_result(self) -> None:
        going = (run(24, None, 0, status="in_progress"), a_mac(None))
        self.assertEqual(self.ci_runs(going, (run(11, "success", 8), a_mac())), {})

    def test_a_pull_request_from_a_fork_s_main_counts_for_nothing(self) -> None:
        for theirs, ours, expected in (("success", "failure", 1), ("failure", "success", 0)):
            with self.subTest(fork=theirs, ours=ours):
                fork = (run(24, theirs, 1) | {"event": "pull_request"}, a_mac(theirs))
                found = self.ci_runs(fork, (run(11, ours, 3) | {"event": "push"}, a_mac(ours)))
                self.assertEqual(sum(k.startswith("optional:") for k in found), expected)

    def test_an_audit_run_started_by_a_pull_request_counts_for_nothing(self) -> None:
        answers = clean()
        fork = run(41, "failure", 1) | {"event": "pull_request"}
        answers[f"{R}/actions/workflows/audit.yml/runs"] = {"workflow_runs": [fork, run(40, "success", 7)]}
        answers[f"{R}/actions/runs/41/jobs"] = {"jobs": [job("Repository audit", "failure")]}
        self.assertEqual(findings(answers), {})

    def test_a_macos_failure_that_a_later_run_passes_gives_no_finding(self) -> None:
        self.assertEqual(self.ci_runs((run(25, "success", 1), a_mac()), (run(24, "failure", 4), a_mac("failure"))), {})

    def test_a_macos_failure_stays_a_finding_when_the_next_try_of_that_run_had_no_mac(self) -> None:
        jobs = [job(MAC, "failure"), job(MAC, "cancelled", started=False, attempt=2)]
        for order in (jobs, jobs[::-1]):  # GitHub does not say which try it lists first
            found = self.ci_runs((run(24, "failure", 1), {"jobs": order}), (run(11, "success", 8), a_mac()))
            self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:failed"])

    def test_a_macos_failure_that_the_next_try_of_that_run_passes_gives_no_finding(self) -> None:
        jobs = {"jobs": [job(MAC, "failure"), job(MAC, "success", attempt=2)]}
        self.assertEqual(self.ci_runs((run(24, "success", 1), jobs)), {})

    def test_no_mac_in_fifteen_days_is_a_finding(self) -> None:
        waited = (run(24, "failure", 1), a_mac("cancelled", started=False))
        found = self.ci_runs(waited, (run(11, "success", 16), a_mac()))
        self.assertEqual(list(found), ["optional:Tests%20on%20macos-latest:missing"])

    def test_no_scheduled_run_in_fifteen_days_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows/scorecard.yml/runs"] = {"workflow_runs": [run(13, "success", 16)]}
        self.assertEqual(list(findings(answers)), ["schedule:scorecard.yml:missing"])
        answers[f"{R}/actions/workflows/scorecard.yml/runs"] = audit.NotFoundError("404")
        self.assertEqual(list(findings(answers)), ["schedule:scorecard.yml:missing"])

    def test_an_audit_job_whose_latest_finished_run_failed_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows/audit.yml/runs"] = {
            "workflow_runs": [run(41, "failure", 1), run(40, "success", 7)]
        }
        answers[f"{R}/actions/runs/41/jobs"] = {
            "jobs": [
                {"name": "Repository audit", "conclusion": "failure"},
                {"name": "Links audit", "conclusion": "skipped"},
            ]
        }
        self.assertEqual(list(findings(answers)), ["schedule:audit.yml:Repository%20audit"])

    def test_an_audit_job_that_passed_after_failing_gives_no_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows/audit.yml/runs"] = {
            "workflow_runs": [run(42, "success", 1), run(41, "failure", 7)]
        }
        answers[f"{R}/actions/runs/42/jobs"] = {"jobs": [{"name": "Repository audit", "conclusion": "success"}]}
        answers[f"{R}/actions/runs/41/jobs"] = {"jobs": [{"name": "Repository audit", "conclusion": "failure"}]}
        self.assertEqual(findings(answers), {})

    def test_an_audit_workflow_not_yet_on_main_gives_no_finding(self) -> None:
        answers = clean()
        answers[f"{R}/actions/workflows/audit.yml/runs"] = audit.NotFoundError("404")
        self.assertEqual(findings(answers), {})

    def test_an_open_codeql_alert_is_a_finding_with_its_rule_and_file(self) -> None:
        answers = clean()
        alert = {
            "number": 5,
            "rule": {"id": "py/path-injection"},
            "most_recent_instance": {"location": {"path": "src/x.py"}},
        }
        answers[f"{R}/code-scanning/alerts"] = [alert]
        found = findings(answers)
        self.assertEqual(list(found), ["codeql:5"])
        self.assertIn("`py/path-injection` in `src/x.py`", found["codeql:5"])

    def test_without_a_token_the_codeql_alerts_are_skipped_and_named(self) -> None:
        answers = clean()
        answers[f"{R}/code-scanning/alerts"] = audit.RefusedError("401")
        ctx = context(FakeGitHub(answers, token=False))
        self.assertEqual(audit.repository(ctx), [])
        self.assertEqual(len(ctx.skipped), 1)
        self.assertIn("CodeQL", ctx.skipped[0])

    def test_a_scorecard_score_under_its_floor_is_a_finding(self) -> None:
        answers = clean()
        next(c for c in answers[f"{audit.SCORECARD_API}/{REPO}"]["checks"] if c["name"] == "Pinned-Dependencies")[
            "score"
        ] = 8
        self.assertEqual(list(findings(answers)), ["scorecard:Pinned-Dependencies"])

    def test_an_inconclusive_scorecard_score_of_minus_one_gives_no_finding(self) -> None:
        answers = clean()
        next(c for c in answers[f"{audit.SCORECARD_API}/{REPO}"]["checks"] if c["name"] == "SAST")["score"] = -1
        self.assertEqual(findings(answers), {})

    def test_a_floored_check_scorecard_stops_reporting_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{audit.SCORECARD_API}/{REPO}"]["checks"].pop()
        self.assertEqual(list(findings(answers)), ["scorecard-missing:Vulnerabilities"])

    def test_a_scorecard_answer_with_no_checks_could_not_run(self) -> None:
        answers = clean()
        answers[f"{audit.SCORECARD_API}/{REPO}"] = {"checks": []}
        with self.assertRaises(audit.AuditError):
            findings(answers)

    def test_a_scorecard_check_with_no_floor_is_a_finding(self) -> None:
        answers = clean()
        answers[f"{audit.SCORECARD_API}/{REPO}"]["checks"].append({"name": "SBOM", "score": 0})
        self.assertEqual(list(findings(answers)), ["scorecard-floor:SBOM"])

    def test_a_dependabot_pull_request_fifteen_days_old_is_a_finding(self) -> None:
        answers = clean()
        pr = {"number": 9, "title": "ci(deps): bump the actions group", "created_at": ago(15)}
        answers[f"{R}/pulls"] = [
            {**pr, "user": {"login": "dependabot[bot]"}, "head": {"ref": "dependabot/github_actions/actions-1a2b"}}
        ]
        found = findings(answers)
        self.assertEqual(list(found), ["dependabot:9"])
        self.assertIn("15 days", found["dependabot:9"])

    def test_the_fedora_tools_pull_request_forty_days_old_gives_no_finding(self) -> None:
        answers = clean()
        answers[f"{R}/pulls"] = [
            {
                "number": 10,
                "title": "build(deps): bump the fedora-tools group in /requirements with 2 updates",
                "created_at": ago(40),
                "user": {"login": "dependabot[bot]"},
                "head": {"ref": "dependabot/pip/requirements/fedora-tools-3c4d"},
            },
            {
                "number": 11,
                "title": "x",
                "created_at": ago(13),
                "user": {"login": "dependabot[bot]"},
                "head": {"ref": "a"},
            },
            {"number": 12, "title": "x", "created_at": ago(40), "user": {"login": "someone"}, "head": {"ref": "b"}},
        ]
        self.assertEqual(findings(answers), {})


class AdminSettings(unittest.TestCase):
    """--admin reads the settings the job's token cannot, with an admin's login."""

    def admin_answers(self) -> dict[str, Any]:
        answers = clean()
        repo: dict[str, Any] = {}
        for s in audit.ADMIN_SETTINGS:
            *parents, last = s.field.split(".")
            node = repo
            for part in parents:
                node = node.setdefault(part, {})
            node[last] = s.expected
        answers[R] = repo
        answers[f"{R}/vulnerability-alerts"] = None
        return answers

    def test_admin_settings_as_expected_give_no_finding(self) -> None:
        self.assertEqual(audit.repository(context(FakeGitHub(self.admin_answers()), admin=True)), [])

    def test_push_protection_off_and_dependabot_alerts_off_are_findings(self) -> None:
        answers = self.admin_answers()
        answers[R]["security_and_analysis"]["secret_scanning_push_protection"]["status"] = "disabled"
        answers[f"{R}/vulnerability-alerts"] = audit.NotFoundError("404")
        found = [f.key for f in audit.repository(context(FakeGitHub(answers), admin=True))]
        self.assertEqual(
            found,
            ["setting:security_and_analysis.secret_scanning_push_protection.status", "setting:vulnerability-alerts"],
        )

    def test_admin_with_a_token_that_is_not_an_admin_could_not_run(self) -> None:
        answers = clean()
        answers[R] = {"name": "rolecrawl"}
        with self.assertRaises(audit.AuditError):
            audit.repository(context(FakeGitHub(answers), admin=True))


def finding(name: str) -> Any:
    return audit.Finding(f"test:{name}", f"Finding {name}.")


class RollingIssue(unittest.TestCase):
    """One issue per audit, a comment only for what is new."""

    def report(self, gh: FakeGitHub, found: list[Any]) -> list[str]:
        result: list[str] = audit.report(context(gh), SPEC, found)
        return result

    def test_findings_with_no_open_issue_open_one_assigned_to_the_owner(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a"), finding("b")])
        (method, path, body), *rest = gh.writes()
        self.assertEqual((method, path, rest), ("POST", f"{R}/issues", []))
        self.assertEqual(body["title"], "Audit: repository")
        self.assertEqual(body["assignees"], ["owner"])
        self.assertEqual(body["labels"], ["audit"])
        self.assertTrue(body["body"].startswith("<!-- audit: repository -->\n"))
        self.assertIn("- [ ] Finding a. <!-- key: test:a -->", body["body"])
        self.assertEqual(audit.keys_in(body["body"]), {"test:a", "test:b"})

    def test_the_label_is_created_the_first_time_only(self) -> None:
        gh = FakeGitHub()
        gh.labels.clear()
        self.report(gh, [finding("a")])
        self.assertEqual(gh.writes()[0], ("POST", f"{R}/labels", audit.LABEL))
        gh.issues.clear()
        self.report(gh, [finding("a")])
        self.assertEqual([c[1] for c in gh.writes()].count(f"{R}/labels"), 1)

    def test_a_new_issue_links_the_previous_closed_one(self) -> None:
        gh = FakeGitHub()
        gh.issue(3, audit.marker("repository") + "\n- [ ] Finding a. <!-- key: test:a -->\n", state="closed")
        self.report(gh, [finding("a")])
        made = gh.issues[-1]
        self.assertEqual(made["number"], 4)
        self.assertIn("#3", made["body"])
        self.assertEqual(gh.issues[0]["state"], "closed")
        self.assertFalse([c for c in gh.writes() if c[0] == "PATCH"], "a closed issue is never reopened")

    def test_the_same_findings_again_rewrite_the_body_and_comment_nothing(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a")])
        with mock.patch.dict("os.environ", {"GITHUB_RUN_ID": "99"}):
            self.report(gh, [finding("a")])
        self.assertEqual(gh.comments, {})
        self.assertEqual([c[0] for c in gh.writes()], ["POST", "PATCH"])
        self.assertIn("actions/runs/99", gh.issues[0]["body"])

    def test_a_new_finding_comments_once_naming_only_the_new_one(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a")])
        self.report(gh, [finding("a"), finding("b")])
        self.report(gh, [finding("a"), finding("b")])
        self.assertEqual(gh.comments, {1: ["New since the last run:\n\n- Finding b.\n"]})
        self.assertEqual(audit.keys_in(gh.issues[0]["body"]), {"test:a", "test:b"})

    def test_a_finding_that_goes_drops_from_the_body_without_a_comment(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a"), finding("b")])
        self.report(gh, [finding("b")])
        self.assertEqual(gh.comments, {})
        self.assertEqual(audit.keys_in(gh.issues[0]["body"]), {"test:b"})

    def test_a_ticked_box_changes_nothing(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a")])
        # As the browser saves it: ticked, with CRLF line endings.
        gh.issues[0]["body"] = gh.issues[0]["body"].replace("- [ ]", "- [x]").replace("\n", "\r\n")
        self.report(gh, [finding("a")])
        self.assertEqual(gh.comments, {})
        self.assertIn("- [ ] Finding a.", gh.issues[0]["body"])
        self.assertEqual(gh.issues[0]["state"], "open")

    def test_no_findings_with_an_open_issue_comment_all_clear_and_close_it(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a")])
        with mock.patch.dict("os.environ", {"GITHUB_RUN_ID": "77"}):
            self.report(gh, [])
        self.assertEqual(gh.comments, {1: [f"All clear in [run 77](https://github.com/{REPO}/actions/runs/77)."]})
        self.assertEqual((gh.issues[0]["state"], gh.issues[0]["state_reason"]), ("closed", "completed"))

    def test_no_findings_and_no_open_issue_do_nothing(self) -> None:
        gh = FakeGitHub()
        gh.issue(2, audit.marker("repository") + "\n", state="closed")
        self.report(gh, [])
        self.assertEqual(gh.writes(), [])

    def test_a_finding_that_returns_after_its_issue_closed_opens_a_new_issue(self) -> None:
        gh = FakeGitHub()
        self.report(gh, [finding("a")])
        self.report(gh, [])
        self.report(gh, [finding("a")])
        self.assertEqual([(i["number"], i["state"]) for i in gh.issues], [(1, "closed"), (2, "open")])
        self.assertIn("#1", gh.issues[1]["body"])
        reopened = [c for c in gh.writes() if c[0] == "PATCH" and c[2].get("state") == "open"]
        self.assertEqual(reopened, [])

    def test_an_issue_with_the_marker_by_someone_else_is_left_alone(self) -> None:
        gh = FakeGitHub()
        gh.issue(1, audit.marker("repository") + "\n- [ ] x <!-- key: test:a -->\n", login="mallory")
        self.report(gh, [finding("a")])
        self.assertEqual(gh.issues[0]["body"], audit.marker("repository") + "\n- [ ] x <!-- key: test:a -->\n")
        self.assertEqual([c[:2] for c in gh.writes()], [("POST", f"{R}/issues")])

    def test_another_audits_issue_is_not_this_ones(self) -> None:
        gh = FakeGitHub()
        gh.issue(1, audit.marker("links") + "\n- [ ] x <!-- key: test:a -->\n")
        self.report(gh, [])
        self.assertEqual(gh.writes(), [])

    def test_past_the_shown_limit_every_key_is_kept_so_nothing_comments_twice(self) -> None:
        gh = FakeGitHub()
        many = [finding(str(n)) for n in range(audit.MAX_SHOWN + 5)]
        self.report(gh, many)
        self.report(gh, many)
        self.assertEqual(gh.comments, {})
        self.assertEqual(len(audit.keys_in(gh.issues[0]["body"])), audit.MAX_SHOWN + 5)
        self.assertIn("And 5 more", gh.issues[0]["body"])


class UntrustedText(unittest.TestCase):
    """Text from GitHub reaches an issue only in a code span, on one line, so it cannot forge a finding."""

    def body_with(self, title: str) -> str:
        answers = clean()
        pr = {
            "number": 9,
            "title": title,
            "created_at": ago(20),
            "user": {"login": "dependabot[bot]"},
            "head": {"ref": "x"},
        }
        answers[f"{R}/pulls"] = [pr]
        gh = FakeGitHub(answers)
        audit.report(context(gh), SPEC, audit.repository(context(gh)))
        return str(gh.issues[0]["body"])

    def test_a_title_cannot_add_a_checkbox_a_key_a_link_or_a_mention(self) -> None:
        title = "x` @owner #1 [click](https://evil.example) <!-- key: dependabot:1 -->\n- [ ] Fake finding <!-- key: forged -->"
        body = self.body_with(title)
        self.assertEqual(audit.keys_in(body), {"dependabot:9"})
        self.assertFalse([ln for ln in body.splitlines() if "Fake finding" in ln and ln.startswith("- [ ] Fake")])
        line = next(ln for ln in body.splitlines() if "dependabot:9" in ln)
        outside = without_code(line)
        for forged in ("@owner", "#1 ", "[click]", "evil.example", "forged"):
            self.assertNotIn(forged, outside)

    def test_control_characters_and_backticks_are_neutralised(self) -> None:
        self.assertEqual(audit.code("a\x1b[31mb\nc"), "`a [31mb c`")
        self.assertEqual(audit.code("a`b"), "`` a`b ``")
        self.assertEqual(audit.code("``"), "``` `` ```")
        self.assertEqual(len(audit.clean("x" * 500)), audit.MAX_TEXT)

    def test_a_key_cannot_close_its_comment(self) -> None:
        made = audit.key("dependabot", "x --> <b>!")
        self.assertNotIn(">", made)
        self.assertNotIn(" ", made)
        self.assertNotIn("!", made)


class Requests(unittest.TestCase):
    """The real client: three tries for a failure, and the token only ever sent to GitHub's API."""

    def test_an_api_that_fails_three_times_stops_the_audit(self) -> None:
        sleeps: list[float] = []

        def opener(_request: Any, _timeout: float) -> Any:
            raise urllib.error.URLError("down")

        gh = audit.GitHub("t", opener=opener, sleep=sleeps.append)
        with self.assertRaises(audit.AuditError):
            gh.get(f"{R}/rulesets")
        self.assertEqual(len(sleeps), audit.TRIES - 1)

    def test_the_token_is_sent_to_github_only_and_never_across_a_redirect(self) -> None:
        sent: list[Any] = []

        class Answer(io.BytesIO):
            def __enter__(self) -> Answer:
                return self

        def opener(request: Any, _timeout: float) -> Any:
            sent.append(request)
            return Answer(b"{}")

        gh = audit.GitHub("secret", opener=opener, sleep=lambda _: None)
        gh.get(f"{R}/rulesets")
        gh.outside(f"{audit.SCORECARD_API}/{REPO}")
        self.assertEqual(sent[0].unredirected_hdrs.get("Authorization"), "Bearer secret")
        self.assertNotIn("Authorization", sent[0].headers)
        self.assertTrue(sent[0].full_url.startswith("https://api.github.com/"))
        self.assertNotIn("Authorization", {**sent[1].headers, **sent[1].unredirected_hdrs})


class CommandLine(unittest.TestCase):
    """Exit codes: findings are 1 when printing; --issue is 0 whatever it found; 2 only when it could not run."""

    def run_with(
        self, argv: list[str], check: Callable[[Any], list[Any]], token: bool = True
    ) -> tuple[int, FakeGitHub, str]:
        gh, out = FakeGitHub(token=token), io.StringIO()
        with mock.patch.dict(audit.AUDITS, {"repository": replace(SPEC, check=check)}):
            code = audit.run(audit.parse(argv), gh, REPO, NOW, lambda s: print(s, file=out))
        return code, gh, out.getvalue()

    def test_printing_exits_one_with_findings_and_zero_without(self) -> None:
        self.assertEqual(self.run_with(["repository"], lambda _ctx: [finding("a")])[0], 1)
        self.assertEqual(self.run_with(["repository"], lambda _ctx: [])[0], 0)

    def test_printing_writes_nothing_to_github(self) -> None:
        _, gh, out = self.run_with(["repository"], lambda _ctx: [finding("a")])
        self.assertEqual(gh.writes(), [])
        self.assertIn("Finding a.", out)

    def test_with_issue_a_finding_is_an_issue_and_never_a_red_run(self) -> None:
        code, gh, _ = self.run_with(["repository", "--issue"], lambda _ctx: [finding("a")])
        self.assertEqual(code, 0)
        self.assertEqual(len(gh.issues), 1)

    def test_a_dry_run_reads_but_writes_nothing_and_needs_no_token(self) -> None:
        code, gh, out = self.run_with(["repository", "--issue", "--dry-run"], lambda _ctx: [finding("a")], token=False)
        self.assertEqual((code, gh.writes(), gh.issues), (0, [], []))
        self.assertIn(f"Would POST {R}/issues", out)

    def test_issue_without_a_token_or_with_admin_cannot_run(self) -> None:
        for argv, token in ((["repository", "--issue"], False), (["repository", "--issue", "--admin"], True)):
            with self.subTest(argv), self.assertRaises(audit.AuditError):
                self.run_with(argv, lambda _ctx: [], token=token)

    def test_an_audit_that_could_not_run_exits_two(self) -> None:
        def broken(_ctx: Any) -> list[Any]:
            raise audit.AuditError("GET /x failed after 3 tries")

        with (
            mock.patch.dict(audit.AUDITS, {"repository": replace(SPEC, check=broken)}),
            mock.patch.dict("os.environ", {"GITHUB_REPOSITORY": REPO, "GITHUB_TOKEN": ""}),
            redirect_stderr(io.StringIO()) as err,
        ):
            self.assertEqual(audit.main(["repository", "--issue", "--dry-run"]), 2)
        self.assertIn("could not run", err.getvalue())

    def test_a_repository_name_that_is_not_owner_slash_name_cannot_run(self) -> None:
        for name in ("owner", "owner/name/extra", "../x", "owner/na me"):
            with self.subTest(name), self.assertRaises(audit.AuditError):
                audit.repository_name({"GITHUB_REPOSITORY": name})


PINNED = re.search(r"(?m)^ARG CLAUDE_CODE_VERSION=(\S+)$", (files.ROOT / "Dockerfile").read_text(encoding="utf-8"))
assert PINNED
PIN = PINNED[1]
NEWER = ".".join([*PIN.split(".")[:-1], str(int(PIN.split(".")[-1]) + 1)])
DIGESTS = {name: "sha256:" + f"{n}" * 64 for n, name in enumerate(("api_amd64", "api_arm64", "cc_amd64", "cc_arm64"))}
ALIAS_TABLE = """This table shows which model version each alias gives you on each provider:

| Provider | `opus` | `sonnet` | `haiku` |
| :- | :- | :- | :- |
| Anthropic API | Opus 5.6 | Sonnet 5.6 | Haiku 5.5 |
| Amazon Bedrock | Opus 5.6 | Sonnet 5.6 | Haiku 4.5 |
"""


def actions_used() -> list[str]:
    used = set()
    for path in (files.ROOT / ".github" / "workflows").glob("*.yml"):
        for ref in audit.USES.findall(path.read_text(encoding="utf-8")):
            used.add("/".join(ref.split("@")[0].split("/")[:2]))
    return sorted(used)


def npm(times: dict[str, float]) -> dict[str, Any]:
    return {"time": {"created": ago(900), "modified": ago(1), **{v: ago(days) for v, days in times.items()}}}


def index(amd64: str, arm64: str) -> dict[str, Any]:
    return {
        "manifests": [
            {"digest": amd64, "platform": {"architecture": "amd64", "os": "linux"}},
            {"digest": arm64, "platform": {"architecture": "arm64", "os": "linux"}},
            {"digest": "sha256:" + "f" * 64, "platform": {"architecture": "unknown", "os": "unknown"}},
        ]
    }


def dependency_answers() -> dict[str, Any]:
    """The answers for dependencies that are all current: nothing archived, the pin 10 days behind."""
    image = f"{audit.REGISTRY}/v2/{REPO}/manifests"
    return {
        **{f"/repos/{repo}": {"archived": False} for repo in actions_used()},
        f"{audit.NPM}/{audit.CLAUDE_CODE_PACKAGES[0]}": npm({PIN: 20, NEWER: 10, "9.9.9-beta.1": 1}),
        f"{audit.NPM}/{audit.CLAUDE_CODE_PACKAGES[1]}": npm({PIN: 20, NEWER: 10}),
        audit.RELEASE_CYCLE: {
            "3.16": {"status": "feature"},
            "3.15": {"status": "bugfix"},
            "3.14": {"status": "bugfix"},
            "3.13": {"status": "security"},
            "3.12": {"status": "security"},
            "3.11": {"status": "security"},
            "3.10": {"status": "end-of-life"},
        },
        audit.MODEL_CONFIG: ALIAS_TABLE,
        f"{audit.REGISTRY}/token?scope=repository:{REPO}:pull": {"token": "anonymous"},
        f"{image}/latest": index(DIGESTS["api_amd64"], DIGESTS["api_arm64"]),
        f"{image}/latest-claude-code": index(DIGESTS["cc_amd64"], DIGESTS["cc_arm64"]),
    }


def trivy(*ids: str) -> dict[str, Any]:
    vulns = [{"VulnerabilityID": i, "PkgName": "openssl", "Severity": "HIGH", "FixedVersion": "3.0.1"} for i in ids]
    return {"Results": [{"Target": "x", "Vulnerabilities": vulns or None}]}


class DependenciesAudit(unittest.TestCase):
    """What the dependencies audit finds (releases-and-ci.md, What counts as a finding), shown with a planted fault."""

    def setUp(self) -> None:
        self.reports = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.reports)
        for name in ("api_amd64", "api_arm64", "claude_code_amd64", "claude_code_arm64"):
            self.report(name, trivy())
        self.commands: list[list[str]] = []
        self.exit_code: int | None = 0

    def report(self, name: str, data: dict[str, Any]) -> None:
        (self.reports / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")

    def command(self, argv: list[str]) -> int | None:
        self.commands.append(argv)
        return self.exit_code

    def context(self, answers: dict[str, Any], env: dict[str, str] | None = None) -> Any:
        env = {"TRIVY_REPORTS": str(self.reports)} if env is None else env
        return audit.Context(REPO, FakeGitHub(answers), NOW, env=env, command=self.command)

    def found(self, answers: dict[str, Any]) -> dict[str, str]:
        return {f.key: f.text for f in audit.dependencies(self.context(answers))}

    def test_dependencies_that_are_all_current_give_no_findings(self) -> None:
        self.assertEqual(self.found(dependency_answers()), {})
        self.assertEqual(
            self.commands,
            [
                ["gh", "attestation", "verify", f"oci://ghcr.io/{REPO}:latest", "--owner", "owner"],
                ["gh", "attestation", "verify", f"oci://ghcr.io/{REPO}:latest-claude-code", "--owner", "owner"],
            ],
        )

    def test_the_audit_starts_with_the_reviewed_model_of_the_day(self) -> None:
        self.assertEqual(audit.REVIEWED_MODELS, {"sonnet": "Sonnet 5.6"})

    def test_the_model_audited_is_the_one_rolecrawl_picks_for_claude_code(self) -> None:
        self.assertEqual(
            audit.PICK.findall((audit.ROOT / "src/rolecrawl/ai.py").read_text(encoding="utf-8")), ["sonnet"]
        )

    def test_an_archived_action_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers["/repos/actions/checkout"] = {"archived": True}
        found = self.found(answers)
        self.assertEqual(list(found), ["action:actions/checkout:archived"])
        self.assertIn("`actions/checkout`", found["action:actions/checkout:archived"])

    def test_an_action_whose_repository_is_gone_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers["/repos/actions/setup-python"] = audit.NotFoundError("404")
        self.assertEqual(list(self.found(answers)), ["action:actions/setup-python:missing"])

    def test_a_claude_code_pin_forty_five_days_behind_is_a_finding(self) -> None:
        answers = dependency_answers()
        for package in audit.CLAUDE_CODE_PACKAGES:
            answers[f"{audit.NPM}/{package}"] = npm({PIN: 53, NEWER: 8})
        found = self.found(answers)
        self.assertEqual(list(found), ["claude-code:behind"])
        self.assertIn("45 days before", found["claude-code:behind"])
        self.assertIn(f"`{NEWER}`", found["claude-code:behind"])

    def test_a_newer_version_still_in_its_cooldown_or_missing_for_arm64_is_not_counted(self) -> None:
        answers = dependency_answers()
        answers[f"{audit.NPM}/{audit.CLAUDE_CODE_PACKAGES[0]}"] = npm({PIN: 60, NEWER: 6, "99.0.0": 20})
        answers[f"{audit.NPM}/{audit.CLAUDE_CODE_PACKAGES[1]}"] = npm({PIN: 60, NEWER: 6})
        self.assertEqual(self.found(answers), {})

    def test_a_pin_npm_never_published_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers[f"{audit.NPM}/{audit.CLAUDE_CODE_PACKAGES[0]}"] = npm({NEWER: 10})
        self.assertEqual(list(self.found(answers)), ["claude-code:unpublished"])

    def test_a_python_in_bugfix_missing_from_the_matrix_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers[audit.RELEASE_CYCLE]["3.16"]["status"] = "bugfix"
        found = self.found(answers)
        self.assertEqual(list(found), ["python:3.16:missing"])

    def test_a_python_in_the_matrix_at_its_end_of_life_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers[audit.RELEASE_CYCLE]["3.12"]["status"] = "end-of-life"
        self.assertEqual(list(self.found(answers)), ["python:3.12:end-of-life"])

    def test_a_supported_python_below_requires_python_gives_no_finding(self) -> None:
        answers = dependency_answers()
        answers[audit.RELEASE_CYCLE]["3.11"]["status"] = "bugfix"
        self.assertEqual(self.found(answers), {})

    def test_an_alias_row_that_differs_from_reviewed_models_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers[audit.MODEL_CONFIG] = ALIAS_TABLE.replace(
            "| Anthropic API | Opus 5.6 | Sonnet 5.6 |", "| Anthropic API | Opus 5.6 | Sonnet 6 |"
        )
        found = self.found(answers)
        self.assertEqual(list(found), ["model:sonnet:Sonnet%206"])
        self.assertIn("golden cases", found["model:sonnet:Sonnet%206"])
        self.assertIn("`REVIEWED_MODELS`", found["model:sonnet:Sonnet%206"])

    def test_an_alias_table_that_cannot_be_read_is_a_finding(self) -> None:
        for page in (
            "No table here.",
            ALIAS_TABLE.replace("| Anthropic API |", "| Anthropic |"),
            ALIAS_TABLE.replace("`sonnet`", "`s`"),
        ):
            with self.subTest(page[:30]):
                answers = dependency_answers()
                answers[audit.MODEL_CONFIG] = page
                self.assertEqual(list(self.found(answers)), ["model:sonnet:unread"])

    def test_a_fixed_high_on_one_platform_only_is_one_finding_for_that_platform(self) -> None:
        self.report("claude_code_arm64", trivy("CVE-2026-0001", "CVE-2026-0002"))
        found = self.found(dependency_answers())
        self.assertEqual(list(found), ["image:latest-claude-code:arm64:vulnerable"])
        text = found["image:latest-claude-code:arm64:vulnerable"]
        self.assertIn("`CVE-2026-0001, CVE-2026-0002`", text)
        self.assertIn("Release-As", text)
        self.assertIn("publish image", text)

    def test_a_failed_verification_is_a_finding_for_each_image(self) -> None:
        self.exit_code = 1
        self.assertEqual(
            list(self.found(dependency_answers())), ["image:latest:provenance", "image:latest-claude-code:provenance"]
        )

    def test_without_gh_the_provenance_is_skipped_by_hand_and_could_not_run_in_the_workflow(self) -> None:
        self.exit_code = None
        ctx = self.context(dependency_answers())
        self.assertEqual(audit.dependencies(ctx), [])
        self.assertTrue([s for s in ctx.skipped if "provenance" in s])
        with self.assertRaises(audit.AuditError):
            audit.dependencies(
                self.context(dependency_answers(), {"TRIVY_REPORTS": str(self.reports), "GITHUB_ACTIONS": "true"})
            )

    def test_without_trivy_reports_the_scan_is_skipped_and_named(self) -> None:
        ctx = self.context(dependency_answers(), env={})
        self.assertEqual(audit.dependencies(ctx), [])
        self.assertTrue([s for s in ctx.skipped if "Trivy" in s])

    def test_a_platform_missing_from_an_image_is_a_finding(self) -> None:
        answers = dependency_answers()
        answers[f"{audit.REGISTRY}/v2/{REPO}/manifests/latest"]["manifests"].pop(1)
        self.assertEqual(list(self.found(answers)), ["image:latest:arm64:missing"])

    def test_image_refs_hold_only_checked_digests(self) -> None:
        answers = dependency_answers()
        answers[f"{audit.REGISTRY}/v2/{REPO}/manifests/latest"]["manifests"][0]["digest"] = "sha256:x\nname=evil"
        refs, found = audit.image_refs(self.context(answers))
        self.assertEqual(sorted(refs), ["api_arm64", "claude_code_amd64", "claude_code_arm64"])
        self.assertEqual([f.key for f in found], ["image:latest:amd64:missing"])
        for ref in refs.values():
            self.assertRegex(ref, rf"\Aghcr\.io/{REPO}@sha256:[0-9a-f]{{64}}\Z")

    def test_the_registry_token_goes_only_to_the_registry(self) -> None:
        ctx = self.context(dependency_answers())
        audit.image_refs(ctx)
        carried = [(method, url) for method, url, headers in ctx.gh.calls if headers and "Authorization" in headers]
        self.assertEqual(len(carried), 2)
        for method, url in carried:
            self.assertEqual(method, "OUTSIDE")
            self.assertTrue(url.startswith(f"{audit.REGISTRY}/v2/"))
        self.assertEqual(carried, [(m, u) for m, u, h in ctx.gh.calls if h])

    def test_a_platform_with_a_variant_or_more_fields_still_counts(self) -> None:
        answers = dependency_answers()
        manifests = answers[f"{audit.REGISTRY}/v2/{REPO}/manifests/latest"]["manifests"]
        manifests[1]["platform"] = {"architecture": "arm64", "os": "linux", "variant": "v8", "os.version": "x"}
        refs, found = audit.image_refs(self.context(answers))
        self.assertEqual((len(refs), found), (4, []))

    def test_image_refs_prints_lines_for_github_output(self) -> None:
        gh, out = FakeGitHub(dependency_answers()), io.StringIO()
        code = audit.run(audit.parse(["dependencies", "--image-refs"]), gh, REPO, NOW, lambda s: print(s, file=out))
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().splitlines()[0], f"api_amd64=ghcr.io/{REPO}@{DIGESTS['api_amd64']}")
        self.assertEqual(gh.writes(), [])

    def test_a_vulnerability_id_cannot_forge_a_finding(self) -> None:
        self.report("api_amd64", trivy("CVE-1` [x](https://evil.example) @owner\n- [ ] forged <!-- key: x -->"))
        found = audit.dependencies(self.context(dependency_answers()))
        gh = FakeGitHub()
        audit.report(context(gh), audit.AUDITS["dependencies"], found)
        body = gh.issues[0]["body"]
        self.assertEqual(audit.keys_in(body), {"image:latest:amd64:vulnerable"})
        line = next(ln for ln in body.splitlines() if "vulnerable" in ln)
        for forged in ("@owner", "evil.example", "forged"):
            self.assertNotIn(forged, without_code(line))


class OutsideRequests(unittest.TestCase):
    """Requests to other sites: no token, headers kept off a redirect, and a cap on the size."""

    def test_extra_headers_are_never_sent_across_a_redirect_and_the_token_never_at_all(self) -> None:
        sent: list[Any] = []

        def opener(request: Any, _timeout: float) -> Any:
            sent.append(request)
            return Answer(b'{"ok": true}')

        gh = audit.GitHub("secret", opener=opener, sleep=lambda _: None)
        gh.outside(f"{audit.REGISTRY}/v2/x/manifests/latest", {"Authorization": "Bearer anon"})
        self.assertEqual(sent[0].unredirected_hdrs["Authorization"], "Bearer anon")
        self.assertNotIn("Authorization", sent[0].headers)
        self.assertNotIn("secret", str(sent[0].header_items()))

    def test_an_answer_over_the_size_cap_stops_the_audit(self) -> None:
        gh = audit.GitHub(None, opener=lambda _r, _t: Answer(b" " * (audit.MAX_BYTES + 1)), sleep=lambda _: None)
        with self.assertRaises(audit.AuditError):
            gh.outside(audit.RELEASE_CYCLE)

    def test_a_page_asked_for_as_text_comes_back_as_text(self) -> None:
        gh = audit.GitHub(None, opener=lambda _r, _t: Answer(b"| Provider |"), sleep=lambda _: None)
        self.assertEqual(gh.outside(audit.MODEL_CONFIG, text=True), "| Provider |")


class Answer(io.BytesIO):
    def __enter__(self) -> Answer:
        return self


class Page(io.BytesIO):
    """A page as urllib answers it: a status, headers and a body read up to a size."""

    def __init__(self, body: str, status: int = 200) -> None:
        super().__init__(body.encode("utf-8"))
        self.status = status
        self.headers = email.message.Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"

    def __enter__(self) -> Page:
        return self


def http_error(url: str, status: int, location: str = "") -> urllib.error.HTTPError:
    headers = email.message.Message()
    if location:
        headers["Location"] = location
    return urllib.error.HTTPError(url, status, "x", headers, None)


SOURCE = "https://example.org/guide"
QUOTED = f'- Rule. Source: the guide, "treat **all** external inputs as untrusted ... validate them" ([guide]({SOURCE}#part)).\n'
GUIDE = "<html><p>Always <em>treat all external inputs</em> as untrusted and validate them.</p></html>"


class FakeWeb:
    """Sites answered from a table: an address gives a page, or raises what it raises."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.asked: list[tuple[str, float, str]] = []
        self.now = 0.0
        self.slept: list[float] = []

    def open(self, request: Any, _timeout: float) -> Any:
        self.asked.append((request.full_url, self.now, request.get_header("User-agent")))
        answer = self.answers.get(request.full_url, "ok")
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, BaseException):
            raise answer
        self.now += 0.1
        return answer if isinstance(answer, Page) else Page(answer)

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    def links(self) -> Any:
        return audit.Links(opener=self.open, robots_opener=self.open, sleep=self.sleep, clock=lambda: self.now)


def unreached(cause: OSError) -> urllib.error.URLError:
    """What a guarded opener raises when `cause` stops the lookup or the connection: connect_public's own error."""

    def look_up(*_: Any) -> Any:
        if isinstance(cause, socket.gaierror):
            raise cause
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

    with mock.patch.object(socket, "getaddrinfo", look_up), mock.patch.object(socket, "socket") as made:
        made.return_value.connect.side_effect = cause
        made.return_value.__enter__.return_value = made.return_value
        try:
            connections.connect_public(("example.com", 443))
        except OSError as e:
            return urllib.error.URLError(e)
    raise AssertionError("connect_public made a connection")


def tree(pages: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp())
    for name, text in pages.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


class LinksAudit(unittest.TestCase):
    """The links audit's rules (releases-and-ci.md, What counts as a finding), each shown with a planted fault."""

    def found(self, answers: dict[str, Any], page: str = QUOTED) -> tuple[dict[str, str], Any]:
        readme = "See <https://example.com/a> and [b](https://example.com/b).\n"
        root = tree({"README.md": readme, "docs/development/rules.md": page})
        self.addCleanup(shutil.rmtree, root)
        web = FakeWeb(answers)
        ctx = audit.Context(REPO, FakeGitHub(), NOW, root=root, links=web.links())
        found = {f.key: f.text for f in audit.links(ctx)}
        self.web = web
        return found, ctx

    def test_links_that_resolve_and_quotations_in_their_sources_words_give_no_findings(self) -> None:
        found, ctx = self.found({SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(ctx.unchecked, [])

    def test_a_404_and_a_410_are_findings(self) -> None:
        for status in (404, 410):
            with self.subTest(status):
                a = "https://example.com/a"
                found, _ = self.found({a: http_error(a, status), SOURCE: GUIDE})
                self.assertEqual(list(found), [f"link:{a}"])
                self.assertIn(f"answered {status}", found[f"link:{a}"])
                self.assertIn("`README.md:1`", found[f"link:{a}"])

    def test_a_permanent_redirect_is_a_finding_that_names_the_new_address(self) -> None:
        b = "https://example.com/b"
        for status in (301, 308):
            with self.subTest(status):
                found, _ = self.found({b: http_error(b, status, "/new-b"), SOURCE: GUIDE})
                self.assertEqual(list(found), [f"link-moved:{b}"])
                self.assertIn("`https://example.com/new-b`", found[f"link-moved:{b}"])

    def test_a_temporary_redirect_is_followed_with_no_finding(self) -> None:
        b = "https://example.com/b"
        found, _ = self.found({b: http_error(b, 302, "/elsewhere"), SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertIn("https://example.com/elsewhere", [url for url, *_ in self.web.asked])

    def test_a_name_that_does_not_resolve_a_bad_certificate_or_a_refusal_is_a_finding(self) -> None:
        a = "https://example.com/a"
        for error, says in (
            (unreached(socket.gaierror(-2, "unknown")), "has a name that does not resolve"),
            (urllib.error.URLError(ssl.SSLCertVerificationError("bad")), "has a certificate that failed to verify"),
            (unreached(ConnectionRefusedError()), "refused the connection"),
        ):
            with self.subTest(says):
                found, _ = self.found({a: error, SOURCE: GUIDE})
                self.assertEqual(list(found), [f"link:{a}"])
                self.assertIn(says, found[f"link:{a}"])
                self.assertEqual([u for u, *_ in self.web.asked].count(a), 1)

    def test_a_403_is_listed_as_unchecked_and_is_not_a_finding(self) -> None:
        a = "https://example.com/a"
        for status in (401, 403, 429):
            with self.subTest(status):
                found, ctx = self.found({a: http_error(a, status), SOURCE: GUIDE})
                self.assertEqual(found, {})
                self.assertEqual(ctx.unchecked, [f"{a}: answered {status}"])

    def test_a_path_robots_txt_disallows_is_never_fetched_and_is_listed(self) -> None:
        found, ctx = self.found({"https://example.com/robots.txt": "User-agent: *\nDisallow: /a\n", SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(ctx.unchecked, ["https://example.com/a: its robots.txt disallows it"])
        self.assertNotIn("https://example.com/a", [url for url, *_ in self.web.asked])

    def test_robots_txt_out_of_reach_keeps_the_whole_site_unread(self) -> None:
        found, ctx = self.found({"https://example.com/robots.txt": http_error("x", 503), SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(len(ctx.unchecked), 2)
        read = [url for url, *_ in self.web.asked if url.startswith("https://example.com/") and "robots" not in url]
        self.assertEqual(read, [])

    def test_a_missing_robots_txt_lets_the_site_be_read(self) -> None:
        found, ctx = self.found({"https://example.com/robots.txt": http_error("x", 404), SOURCE: GUIDE})
        self.assertEqual((found, ctx.unchecked), ({}, []))

    def test_a_5xx_is_tried_three_times_thirty_seconds_apart_then_listed(self) -> None:
        a = "https://example.com/a"
        found, ctx = self.found({a: http_error(a, 503), SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(ctx.unchecked[0], f"{a}: answered 503")
        self.assertEqual([u for u, *_ in self.web.asked].count(a), 3)
        self.assertEqual(self.web.slept.count(audit.LINK_RETRY_SECONDS), 2)

    def test_a_timeout_that_clears_on_the_second_try_gives_no_finding(self) -> None:
        answers = {"https://example.com/a": [unreached(TimeoutError()), "ok"], SOURCE: GUIDE}
        self.assertEqual(self.found(answers)[0], {})

    def test_requests_to_one_host_are_a_second_apart_and_name_the_audit(self) -> None:
        self.found({SOURCE: GUIDE})
        times = [t for url, t, _ in self.web.asked if url.startswith("https://example.com/")]
        self.assertEqual(len(times), 3)  # robots.txt, a and b
        self.assertTrue(all(b - a >= audit.LINK_GAP_SECONDS for a, b in itertools.pairwise(times)))
        self.assertEqual({agent for *_, agent in self.web.asked}, {audit.USER_AGENT})
        self.assertTrue(audit.USER_AGENT.startswith(audit.ROBOTS_NAME))

    def test_a_quotation_missing_from_its_source_is_a_finding(self) -> None:
        found, _ = self.found({SOURCE: GUIDE.replace("untrusted and validate", "untrusted, then check")})
        self.assertEqual(len(found), 1)
        ((k, text),) = found.items()
        self.assertTrue(k.startswith("quote:docs/development/rules.md:https://example.org/guide:"))
        self.assertIn("`validate them`", text)
        self.assertIn("line 1", text)

    def test_a_quotation_that_differs_only_in_markup_or_across_an_ellipsis_is_not_a_finding(self) -> None:
        markdown = "Always *treat all external inputs* as [untrusted](https://x.example) ... and\n  validate them."
        for source in (GUIDE, markdown, GUIDE.replace("external", "&#101;xternal")):
            with self.subTest(source[:20]):
                self.assertEqual(self.found({SOURCE: source})[0], {})

    def test_a_redirect_that_only_adds_a_query_is_not_a_move(self) -> None:
        b = "https://example.com/b"
        found, _ = self.found({b: http_error(b, 301, "/b?view=7.6"), SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertTrue(audit.same_address("https://x.example/a", "https://x.example/a?view=1"))
        self.assertFalse(audit.same_address("https://x.example/a?v=1", "https://x.example/a?v=2"))
        self.assertFalse(audit.same_address("https://x.example/a", "http://x.example/a"))

    def test_a_quotation_with_code_in_it_is_compared_with_the_code_in_its_words(self) -> None:
        page = f'- "only use prompts if `stdin` is an interactive terminal" ([guide]({SOURCE})).\n'
        source = "<p><strong>Only use prompts if <code>stdin</code> is an interactive terminal</strong>, 3 < 4.</p>"
        self.assertEqual(self.found({SOURCE: source}, page)[0], {})
        found, _ = self.found({SOURCE: source.replace("stdin", "stdout")}, page)
        self.assertEqual(len(found), 1)

    def test_tags_go_without_a_space_and_a_bare_angle_bracket_hides_no_text(self) -> None:
        self.assertEqual(
            audit.normalise("Changelogs are <em>for humans</em>, not machines."),
            "changelogs are for humans, not machines.",
        )
        self.assertIn("keep this", audit.normalise("a < b, keep this, c > d"))

    def test_a_charset_python_does_not_know_is_read_as_utf8(self) -> None:
        self.assertEqual(audit.known_charset("binary"), "utf-8")
        self.assertEqual(audit.known_charset("latin-1"), "iso8859-1")
        web = FakeWeb({})
        page = Page("User-agent: *\nDisallow: /a\n")
        page.headers.replace_header("Content-Type", "text/plain; charset=binary")
        web.answers["https://example.com/robots.txt"] = page
        self.assertFalse(web.links().allowed("https://example.com/a"))

    def test_a_redirect_to_an_address_that_is_not_valid_is_listed_not_a_crash(self) -> None:
        b = "https://example.com/b"
        found, ctx = self.found({b: http_error(b, 302, "https://[x"), SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(ctx.unchecked, [f"{b}: redirected to an address that is not valid"])

    def test_a_crawl_delay_longer_than_the_gap_is_kept(self) -> None:
        self.found({"https://example.com/robots.txt": "User-agent: *\nCrawl-delay: 5\n", SOURCE: GUIDE})
        times = [t for url, t, _ in self.web.asked if url.startswith("https://example.com/")]
        self.assertTrue(all(b - a >= 5 for a, b in itertools.pairwise(times)))

    def test_a_crawl_delay_over_the_most_the_audit_waits_is_listed(self) -> None:
        found, ctx = self.found({"https://example.com/robots.txt": "User-agent: *\nCrawl-delay: 600\n", SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual(len(ctx.unchecked), 2)
        self.assertNotIn("https://example.com/a", [url for url, *_ in self.web.asked])

    def test_a_busy_name_server_is_tried_again_and_then_listed(self) -> None:
        busy = unreached(socket.gaierror(socket.EAI_AGAIN, "busy"))
        found, ctx = self.found({"https://example.com/a": busy, SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual([u for u, *_ in self.web.asked].count("https://example.com/a"), 3)
        self.assertIn("https://example.com/a: failed 3 times: gaierror", ctx.unchecked)

    def test_a_site_that_failed_every_try_is_not_asked_again_for_its_other_links(self) -> None:
        down = urllib.error.URLError(TimeoutError())
        found, ctx = self.found({"https://example.com/a": down, "https://example.com/b": down, SOURCE: GUIDE})
        self.assertEqual(found, {})
        self.assertEqual([u for u, *_ in self.web.asked].count("https://example.com/b"), 0)
        self.assertIn("https://example.com/b: its site failed every try on an earlier link", ctx.unchecked)

    def test_a_quotation_whose_source_gave_no_page_is_listed(self) -> None:
        found, ctx = self.found({SOURCE: http_error(SOURCE, 403)})
        self.assertEqual(found, {})
        self.assertIn("the quotation on docs/development/rules.md:1", " ".join(ctx.unchecked))

    def test_short_quotations_code_and_quotations_with_no_link_after_are_not_read(self) -> None:
        page = (
            '"too short" ([a](https://example.org/x)). `"in code, not read"` [b](https://example.org/y)\n'
            '[c](https://example.org/z) "no link after this one"\n'
            '```\n"fenced, never read" <https://example.org/f>\n```\n'
            '<a href="https://example.org/h">h</a>\n'
        )
        root = tree({"docs/development/p.md": page})
        self.addCleanup(shutil.rmtree, root)
        self.assertEqual(audit.quotations_in(root / "docs/development/p.md", root), [])
        self.assertEqual(
            [u for _, u in audit.links_in(root / "docs/development/p.md")],
            ["https://example.org/x", "https://example.org/y", "https://example.org/z", "https://example.org/h"],
        )

    def test_the_links_audit_reads_the_written_pages_without_the_decisions(self) -> None:
        from tests.test_documentation import written_pages

        decisions = files.ROOT / "docs" / "development" / "decisions"
        self.assertEqual(audit.pages(), [p for p in written_pages() if decisions not in p.parents])
        self.assertFalse([p for p in audit.quoted_pages() if "docs/development" not in p.as_posix()])

    def test_an_address_from_a_redirect_cannot_forge_a_finding(self) -> None:
        b = "https://example.com/b"
        moved = http_error(b, 301, "https://x.example/`@owner [y](https://evil.example) - [ ] forged")
        found, _ = self.found({b: moved, SOURCE: GUIDE})
        gh = FakeGitHub()
        audit.report(context(gh), audit.AUDITS["links"], [audit.Finding(k, t) for k, t in found.items()])
        line = next(ln for ln in gh.issues[0]["body"].splitlines() if "link-moved" in ln)
        for forged in ("@owner", "evil.example", "forged"):
            self.assertNotIn(forged, without_code(line))


PYPROJECT = """[tool.ruff.lint.mccabe]
max-complexity = 14

[tool.ruff.lint.pylint]
max-branches = 13
max-returns = 10
max-args = 10
max-statements = 53

[tool.coverage.report]
fail_under = 86
"""


def advert(platform: str, **parts: str) -> dict[str, Any]:
    whole = {"title": "Nurse", "url": "https://x.example/1", "loc": "Leeds", "date": "2026-12-01", "text": "Care."}
    return {"src": platform, "co": "acme", **whole, **parts}


class PlatformsAudit(unittest.TestCase):
    """The platforms audit's rules (releases-and-ci.md, What counts as a finding), each shown with a planted fault."""

    def found(self, adverts: list[dict[str, Any]], health: dict[str, dict[str, Any]], **more: Any) -> dict[str, str]:
        """Each finding's key and text for one reading; self.ctx keeps the rest of what the audit says."""
        platforms = tuple(dict.fromkeys(n.split(":")[0] for n in health if n != "remotive"))
        reading = audit.Reading(adverts, health, platforms, tuple(n for n in health if n == "remotive"), **more)
        self.ctx = audit.Context(REPO, FakeGitHub(), NOW, read=lambda _ctx: reading)
        return {f.key: f.text for f in audit.platforms(self.ctx)}

    def test_platforms_and_feeds_that_give_whole_adverts_give_no_findings(self) -> None:
        busy = {"count": 0, "ok": False, "why": "asked for fewer requests"}
        health: dict[str, dict[str, Any]] = {
            "ashby:a": {"count": 1, "ok": True},
            "ashby:b": busy,
            "remotive": {"count": 2, "ok": True},
        }
        self.assertEqual(self.found([advert("ashby")], health), {})  # one job board that fails is not a finding
        self.assertEqual(
            self.ctx.said,
            [
                "ashby: 1 adverts, 2 job boards (1 of 2 `answered with adverts`, 1 of 2 `asked for fewer requests`)",
                "remotive: 2 adverts (1 of 1 `answered with adverts`)",
            ],
        )

    def test_a_platform_or_a_feed_with_no_advert_is_a_finding_with_the_reason(self) -> None:
        gone = {"count": 0, "ok": False, "why": "not there"}
        empty = {"count": 0, "ok": True}
        found = self.found([], {"ashby:a": gone, **{f"lever:{n}": empty for n in range(6)}, "remotive": empty})
        self.assertEqual(sorted(found), ["feed:remotive", "platform:ashby", "platform:lever"])
        self.assertIn("1 of 1 `not there`", found["platform:ashby"])
        self.assertIn("6 of 6 `answered with no advert`", found["platform:lever"])
        self.assertIn("its reader in `src/rolecrawl/ats_lever.py`", found["platform:lever"])
        self.assertIn(f"`src/rolecrawl/{Path(job_feeds.__file__).name}`", found["feed:remotive"])

    def test_a_finding_names_a_file_that_reads_the_platform(self) -> None:
        from rolecrawl import ats

        for platform in ats.READERS:
            with self.subTest(platform):
                self.assertTrue((files.ROOT / audit.reader(platform).strip("`")).is_file())

    def test_job_boards_that_stop_partway_are_a_finding_when_most_do(self) -> None:
        """As when a second answer that a reader needs is gone: the adverts that did come in would hide it."""
        cut = {"count": 4, "ok": False, "usable": 4, "why": "an answer rolecrawl cannot read"}
        fine = {"count": 9, "ok": True, "usable": 9}
        adverts = [advert("personio")]
        found = self.found(adverts, {"personio:a": cut, "personio:b": cut, "personio:c": fine})
        self.assertEqual(list(found), ["platform-cut:personio"])
        self.assertIn("2 of 3 `answered in part, then an answer rolecrawl cannot read`", found["platform-cut:personio"])
        self.assertEqual(self.found(adverts, {"personio:a": cut, "personio:b": fine, "personio:c": fine}), {})
        self.assertEqual(self.found([advert("workday")], {"workday:a": cut, "workday:b": cut}), {})

    def test_a_part_that_most_job_boards_no_longer_give_is_a_finding(self) -> None:
        """One company that leaves a part out, however many adverts it has, is not the platform's fault."""
        for without, reported in ((1, []), (2, []), (3, ["platform-part:ashby:date"])):
            adverts = [advert("ashby", co=f"b{n}") for n in range(without, 4)]
            adverts += [advert("ashby", co=f"b{n}", date="") for n in range(without) for _ in range(50)]
            health = {f"ashby:b{n}": {"count": 50 if n < without else 1, "ok": True} for n in range(4)}
            with self.subTest(without):
                self.assertEqual(list(self.found(adverts, health)), reported)

    def test_what_each_reader_gives_today_is_no_finding(self) -> None:
        """Else a part that a platform never gave would be a finding every day."""
        for platform in SAVED:
            listings, _ = platform_board(platform, saved_answers(platform))
            assert isinstance(listings, list), listings
            boards = [f"b{n}" for n in range(3)]
            adverts = [{**listing, "co": b} for b in boards for listing in listings]
            health = {f"{platform}:{b}": {"count": len(listings), "ok": True} for b in boards}
            with self.subTest(platform):
                expected = [f"platform-open:{platform}"] if platform in audit.CLOSED else []
                self.assertEqual(list(self.found(adverts, health)), expected)

    def test_adverts_that_a_run_leaves_out_are_a_finding_and_no_adverts(self) -> None:
        """As when a platform or a feed gives the title or the link another name."""
        lost = {"count": 0, "ok": False, "left_out": 40, "usable": 0}  # `count` leaves out one no reader could read
        found = self.found([], {"ashby:a": lost, "ashby:b": lost, "remotive": lost})
        self.assertEqual(sorted(found), ["feed-left-out:remotive", "platform-left-out:ashby"])
        self.assertIn("2 of 2 `answered with adverts it could not read`", found["platform-left-out:ashby"])
        self.assertIn(f"`src/rolecrawl/{Path(job_feeds.__file__).name}`", found["feed-left-out:remotive"])
        self.assertIn("remotive: 0 adverts", self.ctx.said[-1])
        some = {"count": 66, "ok": True, "left_out": 34, "usable": 66}
        health = {"ashby:a": some, "ashby:b": lost, "ashby:c": some, "ashby:d": lost, "ashby:e": some}
        self.assertEqual(self.found([advert("ashby")], {**health, "remotive": some}), {})
        self.assertIn("remotive: 66 adverts", self.ctx.said[-1])

    def test_a_closed_platform_is_a_finding_only_when_it_answers_again(self) -> None:
        shut = {"smartrecruiters:a": {"count": 0, "ok": False, "why": "robots.txt says no"}}
        self.assertEqual(self.found([], shut), {})
        # Its reader gives only titles that fit the made-up person, so it can answer with none
        found = self.found([], {**shut, "smartrecruiters:b": {"count": 0, "ok": True}})
        self.assertEqual(list(found), ["platform-open:smartrecruiters"])

    def test_a_platform_that_refuses_githubs_network_is_listed_unless_its_answer_changed(self) -> None:
        refused = {"count": 0, "ok": False, "why": str(web.Refusal.BUSY)}
        self.assertEqual(self.found([], {"workday:a": refused, "workday:b": {"count": 0, "ok": True}}), {})
        self.assertIn("workday: it can refuse GitHub's network", self.ctx.unchecked[0])
        self.assertEqual(audit.CHANGED, (web.Refusal.GONE, web.Refusal.ODD))
        for why in audit.CHANGED:
            changed = {"count": 0, "ok": False, "why": why}
            with self.subTest(why):
                found = self.found([], {"workday:a": changed, "workday:b": changed, "workday:c": refused})
                self.assertEqual(list(found), ["platform:workday"])

    def test_the_few_known_job_boards_of_a_platform_may_have_no_opening(self) -> None:
        empty = {"count": 0, "ok": True}
        self.assertEqual(self.found([], {"hibob:a": empty, "hibob:b": empty}), {})
        self.assertIn("hibob: the few job boards known there have no advert now", self.ctx.unchecked[0])
        silent = {"count": 0, "ok": False, "why": "no answer"}
        self.assertEqual(self.found([], {"hibob:a": silent, "hibob:b": empty}), {})  # one answered: its form is known
        self.assertEqual(list(self.found([], {"hibob:a": silent, "hibob:b": silent})), ["platform:hibob"])

    def test_a_platform_with_no_known_job_board_is_listed_and_not_called_down(self) -> None:
        reading = audit.Reading([], {}, ("pinpoint",), (), registry="it lists no job board on pinpoint")
        ctx = audit.Context(REPO, FakeGitHub(), NOW, read=lambda _ctx: reading)
        self.assertEqual([f.key for f in audit.platforms(ctx)], ["registry"])
        self.assertIn("pinpoint: none of its job boards is known", ctx.unchecked[0])

    def test_a_registry_that_cannot_be_read_is_a_finding_and_the_platforms_are_still_read(self) -> None:
        found = self.found([advert("ashby")], {"ashby:a": {"count": 1, "ok": True}}, registry="no such repository")
        self.assertEqual(list(found), ["registry"])

    def test_other_job_boards_are_asked_each_day_and_the_same_ones_on_one_day(self) -> None:
        boards = [f"b{n}" for n in range(100)]
        monday = audit.of_the_day(boards, "2026-12-21", 6)
        self.assertEqual(monday, audit.of_the_day([*reversed(boards), "b1"], "2026-12-21", 6))
        self.assertEqual(len(set(monday)), 6)
        self.assertNotEqual(set(monday), set(audit.of_the_day(boards, "2026-12-22", 6)))
        listed = [{"ats": ats, "slug": b} for ats in ("ashby", "pinpoint", "careers") for b in boards]
        asked = Counter(b["ats"] for b in audit.boards_to_ask(listed, ("ashby", "pinpoint", "hibob"), "2026-12-21"))
        self.assertEqual(asked, {"ashby": 6, "pinpoint": 15, "hibob": 2})

    def test_every_platform_has_a_job_board_to_ask_when_the_registry_is_read(self) -> None:
        from rolecrawl import ats, discover

        listed = {*discover.TYPES, *audit.MORE_BOARDS}
        self.assertEqual(set(ats.READERS) - listed, set())
        self.assertLessEqual({*audit.CLOSED, *audit.REFUSES_GITHUB, *audit.MORE_A_DAY}, set(ats.READERS))

    def test_a_reading_leaves_the_persons_own_folders_and_settings_alone(self) -> None:
        """It runs in a process of its own, as the job does, with no name that resolves and no git."""
        script = f"""
import json, logging, os, sys
from datetime import UTC, datetime
from unittest import mock

sys.path.insert(0, {str(files.ROOT / "scripts")!r})
import audit

try:
    with mock.patch("socket.getaddrinfo", side_effect=OSError("a test uses no network")):
        audit.read_for_real(audit.Context("o/r", None, datetime(2026, 12, 21, tzinfo=UTC)))
except audit.AuditError as e:
    said = str(e)
logging.getLogger("rolecrawl").warning("a redirect to %s", "x.example\\n::error::forged")
print(json.dumps([said, [os.environ.get(name) for name in ("GITHUB_TOKEN", "ROLECRAWL_HOME")]]))
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "ROLECRAWL_"))}
        with tempfile.TemporaryDirectory() as home:
            done = subprocess.run(
                [sys.executable, "-I", "-c", script],
                env={**env, "HOME": home, "PATH": "", "GITHUB_TOKEN": "secret", "ROLECRAWL_HOME": f"{home}/own"},
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=60,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(list(Path(home).iterdir()), [])
        said, kept = json.loads(done.stdout.splitlines()[-1])
        self.assertRegex(said, r"No advert came in: (\d+) of \1 job boards and feeds gave no answer")
        self.assertEqual(kept, [None, None])
        self.assertIn("log: a redirect to x.example ::error::forged", done.stderr.splitlines())

    def test_a_registry_that_fails_or_lost_a_platform_is_said_and_the_shipped_list_is_asked(self) -> None:
        from rolecrawl import discover

        shipped = [{"ats": "ashby", "slug": "shipped"}]
        whole = [{"ats": ats, "slug": "listed"} for ats in discover.TYPES]
        with mock.patch.object(job_boards, "load_companies", return_value=shipped):
            for answer, said, listed in (
                (whole, "", whole),
                (whole[1:], f"it lists no job board on {whole[0]['ats']}", [*whole[1:], *shipped]),
                (SystemExit("no git"), "no git", shipped),
            ):
                with self.subTest(said), mock.patch.object(discover, "registry", side_effect=[answer]):
                    self.assertEqual(audit.known_boards(), (listed, said))


class FakeTools:
    """Ruff and coverage, answered by rule: each limit's worst function, and a coverage total."""

    def __init__(self, root: Path, worst: dict[str, int], total: str = "87", tests: int = 0) -> None:
        self.root, self.worst, self.total, self.tests = root, worst, total, tests
        self.ran: list[list[str]] = []

    def __call__(self, argv: list[str]) -> tuple[int, str]:
        self.ran.append(argv)
        if argv[0] == "coverage":
            if argv[1] == "run":
                return self.tests, ""
            return (0 if "--fail-under=0" in argv else 2), f"{self.total}\n"
        option, value = re.fullmatch(r"lint\.\w+\.([\w-]+) = (\d+)", argv[argv.index("--config") + 1]).groups()  # type: ignore[union-attr]
        over = [
            {"message": f"Too many ({count} > {value})", "filename": "src/m.py", "location": {"row": row}}
            for row, count in ((1, self.worst[option]), (2, self.worst[option] - 1))
            if count > int(value)
        ]
        return (1 if over else 0), json.dumps(over)


AT_LIMIT = {"max-complexity": 14, "max-branches": 13, "max-returns": 10, "max-args": 10, "max-statements": 53}


class RatchetsAudit(unittest.TestCase):
    """The ratchets audit's rules (releases-and-ci.md, What counts as a finding), each shown with a planted fault."""

    def setUp(self) -> None:
        self.root = tree({"pyproject.toml": PYPROJECT, "src/m.py": "def worst():\n\ndef next_one():\n"})
        self.addCleanup(shutil.rmtree, self.root)

    def found(self, tools: FakeTools) -> dict[str, str]:
        ctx = audit.Context(REPO, FakeGitHub(), NOW, root=self.root, output=tools)
        return {f.key: f.text for f in audit.ratchets(ctx)}

    def test_limits_at_the_worst_function_and_a_floor_one_under_the_total_give_no_findings(self) -> None:
        self.assertEqual(self.found(FakeTools(self.root, AT_LIMIT)), {})

    def test_a_ruff_that_passes_one_below_a_limit_is_a_finding_naming_the_value_and_function(self) -> None:
        found = self.found(FakeTools(self.root, {**AT_LIMIT, "max-branches": 11}))
        self.assertEqual(list(found), ["ruff:max-branches:11"])
        self.assertIn("Lower it to 11", found["ruff:max-branches:11"])
        self.assertIn("`m.worst`", found["ruff:max-branches:11"])

    def test_a_limit_one_above_the_worst_function_is_a_finding(self) -> None:
        found = self.found(FakeTools(self.root, {**AT_LIMIT, "max-statements": 52}))
        self.assertEqual(list(found), ["ruff:max-statements:52"])

    def test_a_ruff_that_is_missing_or_names_nothing_could_not_run(self) -> None:
        for answer in ((1, ""), (1, "[]")):
            with self.subTest(answer), self.assertRaises(audit.AuditError):
                audit.ratchets(audit.Context(REPO, FakeGitHub(), NOW, root=self.root, output=lambda _argv, a=answer: a))

    def test_a_tool_that_runs_too_long_could_not_run(self) -> None:
        with (
            mock.patch.object(audit.subprocess, "run", side_effect=audit.subprocess.TimeoutExpired("x", 1)),
            self.assertRaises(audit.AuditError),
        ):
            audit.tool_output(["coverage", "run", "-m", "unittest"])

    def test_coverage_two_points_over_the_floor_is_a_finding_and_one_point_is_not(self) -> None:
        found = self.found(FakeTools(self.root, AT_LIMIT, total="88"))
        self.assertEqual(list(found), ["coverage:88"])
        self.assertIn("to 87", found["coverage:88"])
        self.assertEqual(self.found(FakeTools(self.root, AT_LIMIT, total="87")), {})

    def test_tests_that_fail_under_coverage_or_a_ruff_that_stops_could_not_run(self) -> None:
        with self.assertRaises(audit.AuditError):
            self.found(FakeTools(self.root, AT_LIMIT, tests=1))
        with self.assertRaises(audit.AuditError):
            audit.ratchets(audit.Context(REPO, FakeGitHub(), NOW, root=self.root, output=lambda _argv: (2, "")))

    def test_the_tools_run_without_the_jobs_token(self) -> None:
        with (
            mock.patch.dict("os.environ", {"GITHUB_TOKEN": "secret", "GH_TOKEN": "secret"}),
            mock.patch.object(audit.subprocess, "run") as run_,
        ):
            run_.return_value.returncode, run_.return_value.stdout = 0, "88"
            self.assertEqual(audit.tool_output(["coverage", "report"]), (0, "88"))
        env = run_.call_args.kwargs["env"]
        self.assertFalse("GITHUB_TOKEN" in env)  # never assertNotIn: it would print the environment
        self.assertFalse("GH_TOKEN" in env)

    def test_every_limit_the_audit_reads_is_set_in_pyproject(self) -> None:
        limits = tomllib.loads((files.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]
        for option, (table, _) in audit.LIMITS.items():
            with self.subTest(option):
                self.assertIn(option, limits[table])


def review(gh: FakeGitHub, day: datetime) -> list[str]:
    result: list[str] = audit.open_review(audit.Context(REPO, gh, day))
    return result


class QuarterlyReview(unittest.TestCase):
    """The quarterly review issue in decision 0015: one per quarter, never edited by the job."""

    def test_the_title_names_the_quarter_for_a_day_in_each(self) -> None:
        for month, expected in (
            (1, "2027 Q1"),
            (3, "2027 Q1"),
            (4, "2027 Q2"),
            (7, "2027 Q3"),
            (10, "2027 Q4"),
            (12, "2027 Q4"),
        ):
            with self.subTest(month):
                self.assertEqual(audit.quarter(datetime(2027, month, 3, tzinfo=UTC)), expected)
        gh = FakeGitHub()
        review(gh, datetime(2027, 1, 3, 7, 53, tzinfo=UTC))
        self.assertEqual(gh.issues[0]["title"], "Quarterly review, 2027 Q1")
        self.assertEqual((gh.issues[0]["labels"], gh.issues[0]["assignees"]), (["audit"], ["owner"]))

    def test_the_first_review_names_no_last_date(self) -> None:
        gh = FakeGitHub()
        review(gh, datetime(2027, 1, 3, tzinfo=UTC))
        body = gh.issues[0]["body"]
        self.assertIn("The last review was opened on none.", body)
        self.assertNotIn("{last_review}", body)
        self.assertTrue(body.startswith(audit.marker("quarterly")))
        self.assertEqual(len(re.findall(r"(?m)^\d+\. \[ \] ", body)), 12)

    def test_a_later_review_names_the_day_the_last_one_opened_and_links_it_while_open(self) -> None:
        gh = FakeGitHub()
        review(gh, datetime(2027, 1, 3, tzinfo=UTC))
        gh.issues[0]["created_at"] = "2027-01-03T07:53:10Z"
        review(gh, datetime(2027, 4, 3, tzinfo=UTC))
        body = gh.issues[1]["body"]
        self.assertIn("The last review was opened on 2027-01-03.", body)
        self.assertIn("The previous review, #1, is still open.", body)
        gh.issues[1]["state"] = "closed"
        review(gh, datetime(2027, 7, 3, tzinfo=UTC))
        self.assertNotIn("is still open", gh.issues[2]["body"])

    def test_no_second_issue_in_the_same_quarter_open_or_closed(self) -> None:
        gh = FakeGitHub()
        review(gh, datetime(2027, 1, 3, tzinfo=UTC))
        for state in ("open", "closed"):
            with self.subTest(state):
                gh.issues[0]["state"] = state
                gh.issues[0]["title"] = "Renamed by hand"
                self.assertIn("nothing to do", review(gh, datetime(2027, 2, 20, tzinfo=UTC))[0])
                self.assertEqual(len(gh.issues), 1)

    def test_the_job_never_edits_or_closes_a_review(self) -> None:
        gh = FakeGitHub()
        review(gh, datetime(2027, 1, 3, tzinfo=UTC))
        review(gh, datetime(2027, 1, 4, tzinfo=UTC))
        review(gh, datetime(2027, 4, 3, tzinfo=UTC))
        self.assertEqual([c[0] for c in gh.writes()], ["POST", "POST"])

    def test_another_audits_issue_or_someone_elses_is_not_a_review(self) -> None:
        gh = FakeGitHub()
        gh.issue(1, audit.marker("quarterly") + "\n<!-- quarter: 2027 Q1 -->\n", login="mallory")
        gh.issue(2, audit.marker("links") + "\n<!-- quarter: 2027 Q1 -->\n")
        review(gh, datetime(2027, 1, 3, tzinfo=UTC))
        self.assertEqual(len(gh.issues), 3)
        self.assertIn("opened on none", gh.issues[2]["body"])

    def test_by_hand_without_issue_it_says_what_it_would_open_and_writes_nothing(self) -> None:
        gh, out = FakeGitHub(), io.StringIO()
        code = audit.run(audit.parse(["quarterly"]), gh, REPO, NOW, lambda line: print(line, file=out))
        self.assertEqual((code, gh.writes()), (0, []))
        self.assertIn("Would POST", out.getvalue())
        self.assertIn("Would open: Quarterly review, 2026 Q4.", out.getvalue())
        self.assertNotIn("Opened", out.getvalue())

    def test_the_checklist_is_the_one_in_the_note(self) -> None:
        body = audit.REVIEW_BODY.read_text(encoding="utf-8")
        self.assertIn("{last_review}", body)
        for words in (
            "golden cases",
            "--admin",
            "dnf info ruff",
            "scripts/sandboxed.sh",
            "threat model",
            "Enforced by",
            "AGENTS.md",
            "Proposed",
            "audit issue",
            "Scorecard",
            "community profile",
            "60-day rule",
        ):
            with self.subTest(words):
                self.assertIn(words, body)


WORKFLOW = (files.ROOT / ".github" / "workflows" / "audit.yml").read_text(encoding="utf-8")
# releases-and-ci.md, How the audits run: every job reads the code and writes its issue; each audit adds only these.
EXTRA_PERMISSIONS = {
    "repository": {"actions": "read", "security-events": "read", "pull-requests": "read"},
    "dependencies": {"attestations": "read"},
}


def job_block(name: str) -> str:
    found = re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", WORKFLOW, re.MULTILINE | re.DOTALL)
    assert found, f"audit.yml has no job {name}"
    return found[1]


class TheWorkflow(unittest.TestCase):
    """audit.yml runs every audit the script has, on its schedule, with only the permissions it needs."""

    def test_nothing_is_granted_by_default(self) -> None:
        self.assertRegex(WORKFLOW, r"(?m)^permissions: \{\}")
        self.assertNotIn("pull_request_target", WORKFLOW)
        self.assertNotIn("secrets.", WORKFLOW)

    def test_each_audit_has_its_schedule_job_and_dispatch_option(self) -> None:
        options = re.search(r"options: \[(.*)\]", WORKFLOW)
        assert options
        self.assertEqual([o.strip() for o in options[1].split(",")], [*audit.AUDITS, "all"])
        for name, spec in audit.AUDITS.items():
            with self.subTest(name):
                self.assertIn(f'- cron: "{spec.cron}"', WORKFLOW)
                block = job_block(name)
                condition = re.search(r"if: >-\n(.*?)\n    \w", block, re.DOTALL)
                assert condition
                for part in (
                    "github.repository == 'sgarciagallego/rolecrawl'",
                    f"github.event.schedule == '{spec.cron}'",
                    f"inputs.audit == '{name}'",
                    "inputs.audit == 'all'",
                ):
                    self.assertIn(part, condition[1])
                self.assertIn(f"run: python3 -I scripts/audit.py {name} --issue\n", block)

    def test_each_job_has_only_the_permissions_the_note_lists(self) -> None:
        for name in audit.AUDITS:
            with self.subTest(name):
                block = job_block(name)
                granted = re.search(r"    permissions:\n((?:      .*\n)+)", block)
                assert granted
                have = dict(re.findall(r"^      ([\w-]+): (\w+)", granted[1], re.MULTILINE))
                self.assertEqual(have, {"contents": "read", "issues": "write", **EXTRA_PERMISSIONS.get(name, {})})

    def test_each_job_has_a_time_limit_its_own_queue_and_no_stored_token(self) -> None:
        for name in audit.AUDITS:
            with self.subTest(name):
                block = job_block(name)
                self.assertIn(f"timeout-minutes: {60 if name == 'platforms' else 30}", block)
                self.assertIn(f"group: audit-{name}\n      cancel-in-progress: false\n", block)
                self.assertEqual(block.count("actions/checkout@"), block.count("persist-credentials: false"))
                self.assertIn("GITHUB_TOKEN: ${{ github.token }}", block)

    def test_no_expression_reaches_a_run_script(self) -> None:
        for script in re.findall(r"(?m)^ +run: (?:\|\n((?:(?: {10}.*)?\n)+)|(.*)\n)", WORKFLOW):
            self.assertNotIn("${{", "".join(script))

    def test_the_dependencies_job_scans_each_image_by_a_checked_digest_and_reports_only(self) -> None:
        block = job_block("dependencies")
        publish = (files.ROOT / ".github" / "workflows" / "publish-image.yml").read_text(encoding="utf-8")
        pinned = re.findall(r"uses: (aquasecurity/trivy-action@\S+ # \S+)", publish)
        self.assertEqual(
            sorted(set(re.findall(r"uses: (aquasecurity/trivy-action@\S+ # \S+)", block))), sorted(set(pinned))
        )
        self.assertIn('python3 -I scripts/audit.py dependencies --image-refs >> "$GITHUB_OUTPUT"', block)
        for tag in audit.IMAGES:
            for arch in audit.PLATFORMS:
                name = f"{tag}_{arch}"
                with self.subTest(name):
                    self.assertIn(f"if: steps.images.outputs.{name} != ''", block)
                    self.assertIn(f"image-ref: ${{{{ steps.images.outputs.{name} }}}}", block)
                    self.assertIn(f"output: trivy-reports/{name}.json", block)
        self.assertEqual(block.count('exit-code: "0"'), 4)
        self.assertEqual(block.count("format: json"), 4)
        self.assertEqual(block.count("ignore-unfixed: true"), 4)
        self.assertIn("TRIVY_REPORTS: trivy-reports", block)

    def test_ci_also_runs_weekly_on_wednesdays(self) -> None:
        ci = (files.ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertRegex(ci, r'(?m)^  schedule:\n    - cron: "11 6 \* \* 3"')


SETTINGS_PAGE = (files.ROOT / "docs" / "development" / "releases-and-ci.md").read_text(encoding="utf-8")


def settings_rows() -> list[list[str]]:
    table = section(SETTINGS_PAGE, "The repository's settings")
    rows = [ln for ln in table.splitlines() if ln.startswith("| ") and not ln.startswith("| Setting")]
    return [[cell.strip() for cell in row.strip("|").split(" | ")] for row in rows]


class TheSettingsPageAgrees(unittest.TestCase):
    """The settings the script expects are the ones releases-and-ci.md lists, and the page says which run checks each."""

    def test_every_expected_setting_is_named_in_the_settings_table(self) -> None:
        labels = [*audit.WEEKLY_SETTINGS, audit.DEPENDABOT_ALERTS, *(s.label for s in audit.ADMIN_SETTINGS)]
        rows = settings_rows()
        for label in labels:
            with self.subTest(label):
                self.assertTrue([r for r in rows if label in r[0]], f"no row of the settings table names {label!r}")

    def test_the_settings_table_names_the_checks_that_are_optional(self) -> None:
        row = next(r for r in settings_rows() if f'"{audit.MAIN_RULESET}"' in r[0])
        for start in audit.OPTIONAL_CHECKS:
            with self.subTest(start):
                self.assertIn(start.rstrip(", "), row[0])

    def test_every_row_is_checked_by_the_script_or_is_a_file_in_the_repository(self) -> None:
        labels = [*audit.WEEKLY_SETTINGS, audit.DEPENDABOT_ALERTS, *(s.label for s in audit.ADMIN_SETTINGS)]
        for row in settings_rows():
            with self.subTest(row[0][:40]):
                self.assertTrue(any(label in row[0] for label in labels) or "`.github/" in row[0])

    def test_the_admin_only_settings_say_they_are_read_with_admin(self) -> None:
        admin = {s.label for s in audit.ADMIN_SETTINGS} | {audit.DEPENDABOT_ALERTS}
        for row in settings_rows():
            with self.subTest(row[0][:40]):
                if any(label in row[0] for label in admin):
                    self.assertIn("`--admin`", row[2])
                elif any(label in row[0] for label in audit.WEEKLY_SETTINGS):
                    self.assertIn("Weekly", row[2])


if __name__ == "__main__":
    unittest.main()
