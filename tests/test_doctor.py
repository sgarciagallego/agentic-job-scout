"""Whether rolecrawl can work here: each check, what puts it right, and a report with nothing of yours in it."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    after_update,
    ai,
    ai_claude_code,
    ai_http,
    ai_program,
    cli,
    doctor,
    draft,
    files,
    names,
    render,
    research,
    roles,
    run,
    saved_files,
    schedule,
    settings,
    settings_file,
    status,
    systems,
    tracker,
    ui,
    work_marks,
)
from rolecrawl.doctor import ASIDE, FINE, LOOK, WRONG

from .support import CFG, NOTHING_SET_UP, in_the_container, only_in_cloud, posix_only
from .test_status import NOW
from .test_status import Fixture as Standing

SIGNED_IN = '{"loggedIn": true, "email": "alex@example.org", "orgName": "Example Family"}'


class Fixture(Standing):
    """A home where everything is set up and works, and nothing real is started or connected to."""

    def setUp(self) -> None:
        super().setUp()
        career = self.root / "Career"
        career.mkdir()
        self.master = career / "Master CV.html"
        files.write_text(self.master, "<h1>Alex</h1><h2>Work</h2><p>Acme</p>")
        self.cfg |= {"evidence_file": str(self.evidence), "master_cv_path": self.master}
        self.cfg |= {"ai_provider": "claude-code", "claude_backend": "", "review_model": ""}
        (self.vault / ".obsidian" / "snippets").mkdir(parents=True)
        self.base, self.snippet, _ = tracker.paths(self.cfg)
        files.write_text(self.base, "views: []\n")
        files.write_text(self.snippet, ".jt {}\n")
        self.obsidian_has(self.snippet.stem)
        self.schedule_starts(files.SHIPPED.parent)
        self.enterContext(mock.patch.object(doctor, "datetime", wraps=datetime)).now.return_value = NOW
        self.enterContext(mock.patch.dict(os.environ, {"NO_COLOR": "1", "ROLECRAWL_PROGRAM": "rolecrawl"}))
        for name in ("ROLECRAWL_NO_AI", "CLAUDE_CODE_OAUTH_TOKEN", "CHROME_PATH", "DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(name, None)
        for name in ai.all_keys():
            os.environ.pop(name, None)
        files.write_text(status.status_file(self.cfg), "".join(f"- **{k}:** {v}\n" for k, v in self.lines.items()))
        self.missing: set[str] = set()  # programs that are not on this computer
        self.system = NOTHING_SET_UP._replace(watcher=True)
        for target, attribute, value in (
            (schedule, "cron_runs", lambda *_: []),
            (schedule, "timer_stopped", lambda: False),
            (status, "ask_system", lambda: self.system),
            (run, "reachable", lambda *_: True),
            (render, "browser", lambda: "/usr/bin/chromium"),
            (ai_program, "check_version", lambda _: None),
            (render, "to_pdf", lambda source, _cfg, **_: source),
            (systems, "linux", lambda: {"ID": "fedora", "NAME": "Fedora Linux", "VERSION_ID": "45"}),
        ):
            self.enterContext(mock.patch.object(target, attribute, value))
        self.enterContext(mock.patch("shutil.which", side_effect=self.which))
        self.claude = self.enterContext(mock.patch.object(ai_program, "run"))
        self.claude_says(SIGNED_IN)

    def which(self, name: str, *_: Any, **__: Any) -> str | None:
        return None if name in self.missing else name if "/" in name else f"/usr/bin/{name}"

    def claude_says(self, printed: str) -> None:
        self.claude.return_value = subprocess.CompletedProcess([], 0, printed, "")

    def obsidian_has(self, *snippets: str) -> None:
        """Obsidian's own file of what is switched on."""
        files.write_text(self.vault / ".obsidian" / "appearance.json", json.dumps({"enabledCssSnippets": snippets}))

    def schedule_starts(self, code: Path, python: str = sys.executable) -> None:
        """The run's unit, as `schedule` writes it for the rolecrawl in `code`."""
        shipped = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        files.write_text(self.units / "rolecrawl.service", schedule.render_unit(shipped, files.ROOT, python, code=code))

    def not_scheduled(self) -> None:
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()
        (self.units / schedule.TIMER).unlink()
        self.stop_watcher()
        (self.logs / "watch.alive").unlink()
        self.system = NOTHING_SET_UP

    def checks(self) -> list[doctor.Check]:
        return [c for _, checks in doctor.look(self.cfg, []) for c in checks]

    def the_one(self, mark: str) -> doctor.Check:
        """The only check that has not passed, which has this mark."""
        found = [c for c in self.checks() if c.mark != FINE]
        self.assertEqual([c.mark for c in found], [mark], found)
        return found[0]

    def doctor(self, *options: str, trouble: Any = None) -> tuple[str, int]:
        """What `doctor` prints as its result, and its exit code."""
        out = io.StringIO()
        with (
            mock.patch.object(status, "trouble", return_value=trouble or (self.cfg, [])),
            mock.patch("sys.argv", ["rolecrawl doctor", *options]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            try:
                doctor.main()
            except SystemExit as e:
                return out.getvalue(), int(e.code or 0)
        return out.getvalue(), 0


class TheScreen(Fixture):
    """The screen as a whole, its exit code, and what it leaves as it was."""

    def test_with_all_well_it_has_a_line_for_each_group_and_exits_0(self) -> None:
        said, code = self.doctor()
        self.assertEqual(
            said.splitlines()[1:],
            [
                "",
                "  ok Find jobs: your settings have no mistake and job boards answer",
                "  ok Rate them: you are signed in to Claude Code and your evidence is filled in",
                "  ok Draft a CV and letter: your master CV is filled in and chromium makes PDFs",
                "  ok See them: your vault is there, and can be written to",
                "  ok Run every day: the next run is tomorrow at 07:00 and the board is watched",
                "",
                "Everything you have set up works.",
            ],
        )
        self.assertEqual(code, 0)

    def test_one_thing_that_cannot_work_makes_it_exit_1(self) -> None:
        self.base.unlink()
        said, code = self.doctor()
        self.assertEqual(code, 1)
        self.assertIn("  x See them: the board's file is missing.  rolecrawl tracker writes it again.\n", said)
        self.assertNotIn("ok See them", said)
        self.assertTrue(said.endswith("\n\n1 thing to fix.\n"), said)

    def test_a_program_that_is_optional_and_a_schedule_you_did_not_set_up_are_no_problem(self) -> None:
        self.missing |= {"node", "pdftotext"}
        self.not_scheduled()
        said, code = self.doctor()
        self.assertEqual(code, 0)
        self.assertIn("  - Draft a CV and letter: Node.js is not here, so a letter's prose is not checked.", said)
        self.assertIn("  - Run every day: no runs are planned, so each starts only when you start it.", said)
        self.assertTrue(said.endswith("\n\nEverything you have set up works.\n"), said)

    def test_it_changes_no_file_with_any_ai(self) -> None:
        def read(p: Path) -> bytes:
            with contextlib.suppress(PermissionError):  # Windows lets nobody read a lock file that is held
                return p.read_bytes() if p.is_file() else b""
            return b"held"

        def everything() -> dict[str, tuple[int, bytes]]:
            here = [p for folder in (self.root, self.state) for p in folder.rglob("*")]
            return {str(p): (p.stat().st_mtime_ns, read(p)) for p in here}

        for name in ai.PROVIDERS:
            self.cfg["ai_provider"] = name
            with self.subTest(name):
                before = everything()
                self.doctor()
                self.assertEqual(everything(), before)

    def test_it_asks_no_ai_a_question_whichever_it_is(self) -> None:
        with (
            mock.patch.object(ai, "ask", side_effect=AssertionError),
            mock.patch.object(ai_http, "send", side_effect=AssertionError),
        ):
            for name, row in ai.PROVIDERS.items():
                self.claude.reset_mock()
                self.cfg["ai_provider"] = name
                keys = dict.fromkeys(row.keys, "fake-key")
                with self.subTest(name), mock.patch.dict(os.environ, keys):
                    self.doctor()
                    asked = {tuple(call.args[1][1:]) for call in self.claude.call_args_list}
                    self.assertLessEqual(asked, {("auth", "status"), ("--version",)})

    def test_it_ends_in_time_when_nothing_answers(self) -> None:
        never = threading.Event()
        self.addCleanup(never.set)

        def hang(*_: object, **__: object) -> None:
            never.wait()
            raise SystemExit  # as the stand-ins are gone by then, and the real browser would print a page

        hangs: Any = {"side_effect": hang}
        with (
            mock.patch.object(run, "reachable", **hangs),
            mock.patch.object(ai_program, "find", **hangs),
            mock.patch.object(render, "browser", **hangs),
            mock.patch.object(status, "no_evidence", **hangs),
            mock.patch.object(draft, "master_parts", **hangs),
            mock.patch.object(status, "ask_system", **hangs),
            mock.patch.object(schedule, "cron_runs", **hangs),
            mock.patch.object(schedule, "timer_stopped", **hangs),
            mock.patch.object(status.Vault, "read", **hangs),
            mock.patch.object(status, "ANSWER_WITHIN", 0.05),
            mock.patch.object(doctor, "ALL_TRIES", 0.2),
        ):
            found = [c.text for c in self.checks()]
        for late in (doctor.NO_JOB_BOARD, doctor.NO_EVIDENCE_YET, doctor.NO_PDF_YET, doctor.NO_MASTER_YET):
            self.assertIn(late.text, found)
        self.assertIn("Claude Code did not say whether you are signed in", found)
        self.assertIn("your vault is away, or cannot be used", found)

    def test_its_limits_leave_it_under_ten_seconds(self) -> None:
        self.assertLess(doctor.TRY, doctor.ALL_TRIES)
        self.assertLess(max(status.ANSWER_WITHIN, schedule.ASK_WITHIN), doctor.ALL_TRIES)
        self.assertLessEqual(doctor.ALL_TRIES, 8)

    def test_every_line_fits_the_terminal(self) -> None:
        self.missing |= {"node", "pdftotext"}
        self.obsidian_has()
        self.not_scheduled()
        for columns in (80, 50):
            out = io.StringIO()
            out.isatty = lambda: True  # type: ignore[method-assign]
            with (
                self.subTest(columns),
                mock.patch.dict(os.environ, {"COLUMNS": str(columns), "TERM": "dumb"}),
                contextlib.redirect_stderr(out),
            ):
                doctor.show(doctor.look(self.cfg, []))
            self.assertLessEqual(max(map(len, out.getvalue().splitlines())), columns)


class FindJobs(Fixture):
    def test_with_no_settings_it_names_init_and_tries_the_network(self) -> None:
        with mock.patch.object(settings_file, "config_path", return_value=self.root / "none.toml"):
            said, code = self.doctor(trouble=status.trouble())
            with mock.patch.object(run, "reachable", return_value=False):
                offline, _ = self.doctor(trouble=status.trouble())
        self.assertEqual(code, 1)
        self.assertIn("  x Find jobs: rolecrawl is not set up here yet.  Run rolecrawl init to do that.\n", said)
        self.assertNotIn("Rate them", said)
        self.assertIn("  x Find jobs: no job board answers.", offline)

    def test_each_mistake_is_said_on_your_screen_and_only_the_setting_in_a_report(self) -> None:
        files.write_text(self.config, 'salary_floor = "lots"\nmy_secret_plan = 1\n')
        screen, _ = self.doctor(trouble=status.trouble())
        report, _ = self.doctor("--report", trouble=status.trouble())
        self.assertIn("my_secret_plan: not a setting", screen)
        self.assertRegex(report, r"  x Find jobs: your settings have a mistake, in .*salary_floor")
        for private in ("my_secret_plan", "lots", str(self.root)):
            self.assertNotIn(private, report)

    def test_a_step_from_an_older_version_without_settings_is_no_new_setup(self) -> None:
        step = status.Problem("Setup", "Your settings are in config.json.", "Run rolecrawl init.")
        with mock.patch.object(settings_file, "config_path", return_value=self.root / "none.toml"):
            self.assertEqual(doctor.look(None, [step])[0][1][0].text, "an update left a step for init")

    def test_a_step_that_init_has_left_is_a_failure(self) -> None:
        step = status.Problem("Setup", "Your role notes use an older layout.", "Run rolecrawl init.")
        first = doctor.look(self.cfg, [step])[0][1][0]
        self.assertEqual((first.mark, first.text, first.fix), (WRONG, "an update left a step for init", step.fix))
        with mock.patch.object(
            after_update, "init_step", return_value=("Your notes use old names.", "Run rolecrawl init.")
        ):
            self.assertEqual(self.the_one(WRONG).said, "your notes use old names")

    def test_it_runs_when_most_commands_stop_for_init(self) -> None:
        self.assertIn("doctor", cli.CHANGE_NONE)

    def test_a_full_disk_is_named_once(self) -> None:
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(total=1, free=1_000_000)):
            found = [c for c in self.checks() if c.mark != FINE]
            with mock.patch.object(doctor, "on_one_disk", return_value=False):
                apart = [c.text for c in self.checks() if c.mark != FINE]
        self.assertEqual([c.text for c in found], ["the disk with your vault is full"])  # they are on one disk here
        self.assertIn("1 MB left", found[0].said)
        self.assertEqual(apart, ["the disk with rolecrawl's files is full", "the disk with your vault is full"])

    def test_folders_that_cannot_be_written_to_are_named_in_one_line(self) -> None:
        with mock.patch.object(doctor, "can_write", side_effect=lambda folder: folder != saved_files.CACHE):
            self.assertEqual(self.the_one(WRONG).text, "rolecrawl cannot write to its cache folder")
        with mock.patch.object(doctor, "can_write", return_value=False):
            self.assertEqual(self.the_one(WRONG).text, "rolecrawl cannot write to its data, state and cache folders")


class RateThem(Fixture):
    def test_one_that_is_signed_out_says_how_to_sign_in(self) -> None:
        self.claude_says('{"loggedIn": false}')
        found = self.the_one(WRONG)
        self.assertEqual((found.text, found.first), ("Claude Code is signed out", ""))
        self.assertIn("run `claude` where rolecrawl runs and sign in", found.fix)

    def test_an_answer_that_says_neither_is_no_failure(self) -> None:
        for printed in ("", "Not JSON", "[]", "{}", '{"loggedIn": "yes"}'):
            with self.subTest(printed):
                self.claude_says(printed)
                self.assertEqual(self.the_one(LOOK).text, "Claude Code did not say whether you are signed in")

    def test_nothing_else_that_claude_code_says_of_you_is_kept(self) -> None:
        with self.assertNoLogs():
            self.assertNotRegex(repr(self.checks()), "(?i)alex@|family")

    def test_it_never_says_that_a_plan_has_calls_left(self) -> None:
        said, _ = self.doctor()
        self.assertNotRegex(said, r"(?i)\b(calls?|limit|quota|left)\b")

    def test_a_program_that_is_not_here_or_too_old_is_named_for_init_to_say_first(self) -> None:
        self.missing.add("claude")
        found = self.the_one(WRONG)
        self.assertEqual(
            (found.text, found.first), ("Claude Code is not here, or cannot be used as it is", "Claude Code")
        )
        self.assertIn("is missing where rolecrawl runs", found.said)
        self.cfg["ai_provider"] = "codex"
        too_old = ai.Failed(ai.Fault.MISSING, "The Codex here is 0.1.0, and rolecrawl needs a later one. Update Codex.")
        with mock.patch.object(ai_program, "check_version", side_effect=too_old):
            found = self.the_one(WRONG)
        self.assertEqual(found.first, "Codex")
        self.assertIn("the Codex here is 0.1.0", found.said)

    def test_a_key_that_is_missing_and_one_that_is_set(self) -> None:
        for name in ("openai", "gemini", "mistral"):
            row = ai.PROVIDERS[name]
            self.cfg["ai_provider"] = name
            with self.subTest(name):
                found = self.the_one(WRONG)
                self.assertEqual((found.text, found.first), (f"there is no key for {row.label}", ""))
                self.assertIn(row.key_page, found.fix)
                with mock.patch.dict(os.environ, {row.keys[0]: "fake-key-0000"}):
                    checks = self.checks()
                self.assertIn(f"there is a key for {row.label}", [c.text for c in checks if c.mark == FINE])
                self.assertNotIn("fake-key-0000", repr(checks))

    def test_the_anthropic_package_is_needed_beside_its_key(self) -> None:
        self.cfg["ai_provider"] = "anthropic"
        with (
            mock.patch.dict(sys.modules, {"anthropic": None}),
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "fake-key-0000"}),
        ):
            self.assertEqual(self.the_one(WRONG).first, "the anthropic package")

    def test_a_server_of_your_own_is_looked_for_at_its_address(self) -> None:
        self.cfg |= {"ai_provider": "openai-compatible", "ai_url": "https://box.example/v1", "review_model": "m"}
        asked: list[Any] = []

        def nothing_at(*at: Any) -> bool:
            asked.extend(at)
            return not at

        with mock.patch.object(run, "reachable", side_effect=nothing_at):
            found = self.the_one(WRONG)
        self.assertEqual(asked, [("box.example", 443)])
        self.assertEqual(found.text, "your AI server does not answer at the address in ai_url")
        self.assertNotIn("box.example", repr(found))
        self.cfg |= {"ai_provider": "ollama", "ai_url": ""}
        self.assertEqual([c for c in self.checks() if c.mark != FINE], [])

    def test_the_ai_that_drafts_is_looked_at_with_the_drafts_and_only_when_you_draft(self) -> None:
        self.cfg["draft_provider"] = "mistral"
        groups = dict(doctor.look(self.cfg, []))
        self.assertIn("there is no key for Mistral", [c.text for c in groups[doctor.DRAFT]])
        self.assertNotIn("Mistral", repr(groups[doctor.RATE]))
        self.cfg["master_cv_path"] = None
        self.assertNotIn("Mistral", repr(self.checks()))

    def test_calls_that_are_switched_off_are_said(self) -> None:
        with mock.patch.dict(os.environ, {"ROLECRAWL_NO_AI": "1"}):
            self.assertIn("ROLECRAWL_NO_AI", self.the_one(WRONG).fix)

    def test_a_token_is_named_as_one_that_only_a_call_can_judge(self) -> None:
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "fake-token-0000"}):
            found = [c.text for c in self.checks() if c.mark == FINE]
        self.assertIn("there is a token for Claude Code", found)
        self.claude.assert_not_called()

    def test_a_key_that_claude_code_is_not_given_is_named_only_when_rolecrawls_own_file_has_it(self) -> None:
        home = self.root / "home"
        home.mkdir()
        key = mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(home), "ANTHROPIC_API_KEY": "fake-key-0000"})
        with key:
            self.assertEqual([c for c in self.checks() if c.mark != FINE], [])
            files.write_text(home / "env", "ANTHROPIC_API_KEY=fake-key-0000\n")
            (home / "env").chmod(0o600)
            found = self.the_one(ASIDE)
        self.assertIn(found.fix, ai_claude_code.KEY_UNUSED)
        self.assertNotIn("fake-key-0000", repr(found))

    def test_evidence_with_most_of_the_template_left_stops_runs_and_with_one_line_left_does_not(self) -> None:
        template = files.find("templates/Evidence.md").read_text(encoding="utf-8")
        files.write_text(self.evidence, template)
        found = self.the_one(WRONG)
        self.assertEqual(found.text, "your evidence is still the template, so no run starts")
        self.assertTrue(found.later)  # init's next steps say to fill it in
        one = min(re.findall(r"\[[^\]\n]{4,}\]", template), key=len)
        files.write_text(self.evidence, f"I made a design system. {one}\n")
        self.assertEqual(self.the_one(LOOK).text, "your evidence still has 1 placeholder of the template")

    def test_evidence_that_is_gone_or_unreadable_is_a_failure(self) -> None:
        self.evidence.write_bytes(b"caf\xe9")
        self.assertEqual(self.the_one(WRONG).text, "your evidence file cannot be used")
        with only_in_cloud({self.evidence}):
            self.assertEqual(doctor.your_evidence(self.cfg).mark, WRONG)
        self.evidence.unlink()
        self.assertEqual(self.the_one(WRONG).text, "your evidence file is not there")

    def test_your_own_copies_are_named_and_a_mistake_in_a_prompt_is_a_failure(self) -> None:
        mine = self.root / "mine"
        (mine / "prompts").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(mine)}):
            self.assertEqual(doctor.own_copies(), [])
            shipped = files.find("prompts/review.md").read_text(encoding="utf-8")
            files.write_text(mine / "prompts" / "review.md", shipped)
            self.assertEqual([c.text for c in doctor.own_copies()], ["your own copy of prompts/review.md is used"])
            files.write_text(mine / "prompts" / "review.md", f"{shipped}\n{{{{jane}}}}\n")
            (found,) = doctor.own_copies()
            self.assertEqual((found.mark, found.first), (WRONG, "your copy of prompts/review.md"))
            self.assertIn("jane", found.each[0])
            self.assertNotIn("jane", found.text)
            (mine / "prompts" / "review.md").write_bytes(shipped.encode() + b"caf\xe9")
            (found,) = doctor.own_copies()
            self.assertIn("is saved in another encoding", found.each[0])
            with mock.patch.object(files, "read_text", side_effect=PermissionError(13, "Permission denied")):
                self.assertIn("review.md cannot be read: Permission denied", status.mistakes_in("prompts/review.md")[0])
            self.assertEqual(doctor.copies_to_mend(), ["your copy of prompts/review.md"])
            (mine / "prompts" / "review.md").unlink()
            (mine / "data").mkdir()
            for name, text, said in (
                ("models.toml", '{"', "models.toml has a mistake on line 1"),
                ("models.toml", 'prices = ["a"]', "prices as a list in place of [prices]"),
                (
                    "models.toml",
                    '[prices.openai]\n"a-model" = { input = "2.0" }',
                    "is not a number, for a-model of openai",
                ),
                ("gap-labels.toml", "[gaps]\n", "gap-labels.toml has no [same_tool]"),
            ):
                files.write_text(mine / "data" / name, text)
                (found,) = doctor.own_copies()
                self.assertEqual((found.mark, found.text), (WRONG, f"your own copy of data/{name} has a mistake"))
                self.assertIn(said, found.each[0])
                (same,) = status.mistaken_lists()
                self.assertEqual(status.in_two(found.each[0])[0], same.what)
                self.assertIn(same.fix, (found.fix, status.in_two(found.each[0])[1]))
                (mine / "data" / name).unlink()
            files.write_text(mine / "data" / "companies.json", '{"')  # which rolecrawl reads only as it ships
            self.assertEqual(doctor.own_copies(), [])

    def test_your_old_research_deep_prompt_is_named_with_what_replaced_it_and_left_in_place(self) -> None:
        old = self.root / research.OLD_DEEP_PROMPT
        old.parent.mkdir()
        files.write_text(old, "My old deep prompt.\n")
        with mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(self.root)}):
            (found,) = doctor.own_copies()
        self.assertEqual((found.mark, found.first), (LOOK, ""))
        self.assertIn("prompts/research-deep.md is no longer read", found.text)
        self.assertIn("prompts/research-web.md and prompts/research-writing.md", found.fix)
        self.assertEqual(old.read_text(encoding="utf-8"), "My old deep prompt.\n")


class DraftThem(Fixture):
    def test_with_no_master_cv_nothing_else_of_drafting_is_asked_for(self) -> None:
        self.cfg["master_cv_path"] = None
        self.missing |= {"node", "pdftotext"}
        with mock.patch.object(render, "browser", side_effect=AssertionError):
            self.assertIn("nothing is drafted", self.the_one(ASIDE).text)

    def test_a_master_cv_is_checked_as_a_draft_would(self) -> None:
        files.write_text(self.master, files.find("templates/master-cv.html").read_text(encoding="utf-8"))
        found = self.the_one(LOOK)
        self.assertIn("is still the template", found.said)
        self.assertTrue(found.later)
        self.master.unlink()
        self.assertEqual(self.the_one(WRONG).text, "your master CV is not there")
        self.cfg["master_cv_path"] = self.master.with_suffix(".docx")
        self.assertEqual(self.the_one(WRONG).text, "your master CV is not an HTML file")

    def test_a_missing_browser_is_a_failure_once_your_master_cv_is_filled_in(self) -> None:
        with mock.patch.object(render, "browser", side_effect=render.RenderError("none")):
            self.assertEqual(self.the_one(WRONG).fix, "To install it: sudo dnf install chromium.")
            files.write_text(self.master, files.find("templates/master-cv.html").read_text(encoding="utf-8"))
            found = [c for c in self.checks() if c.mark != FINE]
        self.assertEqual([c.mark for c in found], [LOOK, LOOK])
        self.assertIn("which your first draft needs", found[1].text)

    def test_a_chrome_path_that_is_no_file_is_said_as_it_is(self) -> None:
        with mock.patch.dict(os.environ, {"CHROME_PATH": "/x"}), mock.patch.object(render, "browser", BROWSER):
            self.assertIn("CHROME_PATH is /x, which is not a file", self.the_one(WRONG).fix)
            with in_the_container():
                fix = doctor.pdf_printer(self.cfg).fix
        self.assertIn("CHROME_PATH is /x, which is not a file in the container. Take it out of .env on the server", fix)

    def test_the_browser_prints_a_page_with_nothing_of_yours_and_in_a_few_seconds(self) -> None:
        with mock.patch.object(render, "to_pdf") as printed:
            self.assertEqual(doctor.pdf_printer(self.cfg).mark, FINE)
        cfg = printed.call_args.args[1]
        self.assertEqual((cfg["master_cv_path"], cfg["secrets_file"], cfg["applicant_name"]), (None, None, ""))
        self.assertEqual(cfg["writing_guides"], [])  # one that cannot be read is no fault of the browser's
        self.assertEqual(printed.call_args.kwargs["limit"], doctor.TRY)

    def test_a_browser_that_prints_nothing_is_a_failure_and_a_slow_one_is_not(self) -> None:
        failed = render.RenderError("the browser made no PDF of try.html. Try again. The last it said: no space")
        with mock.patch.object(render, "to_pdf", side_effect=failed):
            found = self.the_one(WRONG)
        self.assertEqual(found.text, "the browser makes no PDF")
        self.assertTrue(found.fix.startswith("The last it said: no space. "), found.fix)
        with mock.patch.object(render, "to_pdf", side_effect=render.SlowError("too long")):
            self.assertEqual(self.the_one(LOOK), doctor.NO_PDF_YET)


BROWSER, TIMER_STOPPED = render.browser, schedule.timer_stopped  # the real ones, which the fixture stands in for


class SeeThem(Fixture):
    def test_a_vault_that_is_not_there_is_the_only_thing_said_of_the_board(self) -> None:
        self.vault.rename(self.root / "Unplugged")
        found = dict(doctor.look(self.cfg, []))[doctor.SEE]
        self.assertEqual([c.text for c in found], ["your vault is away, or cannot be used"])
        self.assertIn(str(self.vault.name), found[0].said)

    def test_a_vault_that_does_not_answer_holds_up_nothing(self) -> None:
        never = threading.Event()
        self.addCleanup(never.set)
        with (
            mock.patch.object(status.Vault, "read", side_effect=never.wait),
            mock.patch.object(status, "ANSWER_WITHIN", 0.05),
        ):
            found = dict(doctor.look(self.cfg, []))[doctor.SEE]
        self.assertIn("did not answer", found[0].said)

    def test_colours_that_are_off_say_where_to_turn_them_on_and_are_no_problem(self) -> None:
        self.obsidian_has("another")
        self.assertIn("switch on job-tracker under CSS snippets", self.the_one(ASIDE).fix)
        (self.vault / ".obsidian" / "appearance.json").unlink()
        files.write_text(self.vault / ".obsidian" / "app.json", "{}")  # as in a vault that is new
        self.assertEqual(self.the_one(ASIDE).text, "the board's colours are off")
        self.snippet.unlink()  # you did not want them
        self.assertEqual([c for c in self.checks() if c.mark != FINE], [])

    def test_where_obsidian_keeps_no_settings_nothing_is_said_of_the_colours(self) -> None:
        (self.vault / ".obsidian" / "appearance.json").unlink()  # as on a server, which gets the notes alone
        files.write_text(tracker.paths(self.cfg)[2], "{}")  # rolecrawl's own
        self.assertEqual([c for c in self.checks() if c.mark != FINE], [])

    def test_a_vault_that_cannot_be_written_to_is_a_failure(self) -> None:
        with mock.patch.object(roles, "_can_write", return_value=False):
            self.assertIn("cannot be written to", self.the_one(WRONG).said)


class EveryDay(Fixture):
    def test_a_schedule_that_starts_a_copy_that_is_gone_is_a_failure(self) -> None:
        self.schedule_starts(self.root / "Old clone" / "src")
        found = self.the_one(WRONG)
        self.assertEqual(found.text, "the schedule starts a copy of rolecrawl that is gone")
        self.assertIn("To start this one, run rolecrawl schedule.", found.fix)

    def test_a_schedule_that_starts_another_copy_is_worth_a_look(self) -> None:
        other = self.root / "clone" / "src"
        (other / "rolecrawl").mkdir(parents=True)
        files.write_text(other / "rolecrawl" / "__main__.py", "")
        self.schedule_starts(other)
        self.assertEqual(self.the_one(LOOK).text, "the schedule starts another copy of rolecrawl than this")

    def test_a_schedule_that_starts_a_python_that_is_gone_is_a_failure(self) -> None:
        self.schedule_starts(files.SHIPPED.parent, "/opt/python3.12/bin/python3")
        self.missing.add("/opt/python3.12/bin/python3")
        self.assertEqual(self.the_one(WRONG).text, "the schedule starts a Python that is gone")

    def test_a_crontab_beside_the_timer_starts_each_run_twice(self) -> None:
        with mock.patch.object(schedule, "cron_runs", return_value=["0 7 * * * rolecrawl run"]):
            self.assertIn("each one happens twice", self.the_one(LOOK).text)

    def test_a_timer_that_is_off_and_a_watcher_that_is_dead_are_failures(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        found = self.the_one(WRONG)
        self.assertEqual((found.text, found.later), ("the watcher has stopped", False))
        self.assertIn("It last looked at the board today at 13:50", found.said)
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()
        found_all = [c.text for c in self.checks() if c.mark == WRONG]
        self.assertEqual(found_all, ["the timer that starts the runs is off", "the watcher has stopped"])

    def test_a_timer_that_is_switched_on_and_not_started_is_a_failure(self) -> None:
        for code, state, stopped in ((0, "active", False), (3, "inactive", True), (1, "", False)):  # "": no session bus
            answer = subprocess.CompletedProcess([], code, f"{state}\n", "")
            with self.subTest(state), mock.patch.object(schedule, "tool", return_value=answer):
                self.assertIs(TIMER_STOPPED(), stopped)
        with mock.patch.object(schedule, "timer_stopped", return_value=True):
            found = self.the_one(WRONG)
        self.assertEqual(found.text, "the timer is installed but not started, so it starts no run")

    def test_cards_that_wait_with_no_watcher_are_worth_a_look(self) -> None:
        self.card("Brightwell", names.TO_DRAFT)
        self.not_scheduled()
        found = [c for c in self.checks() if c.mark == LOOK]
        self.assertEqual([c.text for c in found], ["cards wait, and nothing watches the board"])

    def test_desktop_alerts_are_asked_for_only_at_a_desktop(self) -> None:
        self.missing.add("notify-send")
        self.assertEqual([c for c in self.checks() if c.mark != FINE], [])
        with mock.patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}):
            self.assertIn("no alerts on your desktop", self.the_one(ASIDE).text)

    def test_in_the_container_it_names_no_command_that_nobody_can_run_there(self) -> None:
        self.missing |= {"node", "pdftotext"}
        self.not_scheduled()
        self.system = NOTHING_SET_UP._replace(watcher=True)  # as compose.yaml starts it
        with (
            mock.patch.object(systems, "in_image", return_value=True),
            mock.patch.object(render, "browser", side_effect=render.RenderError("none")),
            mock.patch.object(schedule, "cron_runs", side_effect=AssertionError),
        ):
            said, _ = self.doctor()
        self.assertIn("(the container)", said)
        self.assertIn("the watcher has not been started yet", said)
        self.assertIn("docker compose up -d, outside the container", said)
        for wrong in ("sudo", "crontab", "rolecrawl schedule", "systemd"):
            self.assertNotIn(wrong, said)

    def test_in_the_container_what_is_on_the_server_is_mended_there(self) -> None:
        self.claude_says("no answer")
        with (
            in_the_container(),
            mock.patch.object(schedule, "cron_runs", return_value=[]),
            mock.patch.object(doctor, "can_write", return_value=False),
            mock.patch.object(render, "to_pdf", side_effect=render.RenderError("no space")),
        ):
            fixes = {c.text: c.fix for c in self.checks() if c.mark != FINE}
        said = " ".join(fixes.values())
        self.assertIn("deployment.md#cannot-be-written-to", said)
        self.assertIn("put the token in .env on the server", said)
        self.assertIn("build or download the image again", said)
        for nobody_can in ("Run claude to see", "CHROME_PATH", "Let your account"):
            self.assertNotIn(nobody_can, said)


class WhatTheScheduleStarts(unittest.TestCase):
    """The Python and the package's folder, read back from what `schedule` wrote for each system."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(schedule, "USER_UNITS", self.root))
        self.enterContext(mock.patch.object(schedule, "LAUNCH_AGENTS", self.root))

    @posix_only("Windows has no systemd")
    def test_the_systemd_unit_is_read_as_systemd_reads_it(self) -> None:
        (self.root / "timers.target.wants").mkdir()
        (self.root / "timers.target.wants" / schedule.TIMER).symlink_to(self.root / schedule.TIMER)
        shipped = (schedule.UNITS / "rolecrawl.service").read_text(encoding="utf-8")
        with mock.patch.object(sys, "platform", "linux"):
            for python, code in (
                ("/usr/bin/python3", Path.home() / "Code" / "rolecrawl" / "src"),
                ("/opt/a b/python3", Path.home() / "My 100% $new clone" / "src"),
                ('/opt/a "quoted" $one/python3', Path("/srv/rolecrawl/src")),
            ):
                with self.subTest(python):
                    unit = schedule.render_unit(shipped, files.ROOT, python, code=code)
                    files.write_text(self.root / "rolecrawl.service", unit)
                    self.assertEqual(schedule.what_it_starts([]), (python, code))
            files.write_text(self.root / "rolecrawl.service", "[Service]\nExecStart=/home/me/my-script\n")
            self.assertIsNone(schedule.what_it_starts([]))

    @posix_only("Windows has no cron")
    def test_the_cron_line_is_read_as_a_shell_reads_it(self) -> None:
        lines = schedule.cron_line(CFG, "/opt/a 100%/python3")
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(schedule.what_it_starts(lines), ("/opt/a 100%/python3", files.SHIPPED.parent))
            self.assertIsNone(schedule.what_it_starts(["0 7 * * * /home/me/bin/rolecrawl run"]))
            self.assertIsNone(schedule.what_it_starts([]))

    def test_the_mac_agent_is_read_from_its_plist(self) -> None:
        import plistlib

        with mock.patch.object(sys, "platform", "darwin"):
            self.assertIsNone(schedule.what_it_starts([]))
            schedule.agent_file().write_bytes(plistlib.dumps(schedule.launch_agent(CFG)))
            self.assertEqual(schedule.what_it_starts([]), (schedule.python_for(CFG), files.SHIPPED.parent))


# Made-up details of a person, each in a place that rolecrawl reads: none may be in a report.
PRIVATE = (
    "Marisol", "Quennell", "quennell.example", "Zandvoort", "Brightwater", "Kestrelbank", "Halyard", "Oxbow",
    "Tamsin", "secret-topic", "91234", "Lighthouse Keeper", "Vault of", "pinnace", "corvette", "fake-key",
)  # fmt: skip


class ForABugReport(Fixture):
    """`--report` is pasted where anyone can read it, so it holds nothing that could tell who someone is."""

    def setUp(self) -> None:
        super().setUp()
        self.home = self.root / "Marisol Quennell"
        self.home.mkdir()
        vault = self.home / "Vault of Marisol"
        self.vault.rename(vault)
        self.vault, jobs = vault, vault / "Job search"
        self.evidence = self.evidence.rename(self.home / "Tamsin.md")
        self.master = self.master.rename(self.home / "Halyard.html")
        self.cfg |= {"vault": vault, "tracker_dir": jobs, "roles_dir": jobs / "Roles"}
        self.cfg |= {
            "evidence_file": str(self.evidence),
            "master_cv_path": self.master,
            "applicant_name": "Marisol Quennell",
            "first_name": "Marisol",
            "candidate": "a Lighthouse Keeper in Zandvoort",
            "commutable": ["Zandvoort"],
            "job_titles": ["Lighthouse Keeper"],
            "watchlist": [{"name": "Brightwater", "url": "https://jobs.lever.co/kestrelbank"}],
            "salary_floor": 91234,
            "review_model": "corvette",
            "notify_url": "https://ntfy.sh/secret-topic",
            "documents_url": "https://quennell.example/documents",
            "elevator_pitch": "I am Marisol",
        }
        self.claude_says('{"loggedIn": true, "email": "marisol@quennell.example", "orgName": "Quennell"}')
        self.card("Brightwater, Lighthouse Keeper", names.DRAFT_FAILED)
        self.card("Halyard, Lighthouse Keeper", names.TO_DRAFT)
        said = f"- **{status.LAST_ATTEMPT}:** 2026-12-24 07:01, stopped: Brightwater broke. See Tamsin.\n"
        files.write_text(status.status_file(self.cfg), said)

    def report(self, trouble: Any = None) -> str:
        said, _ = self.doctor("--report", trouble=trouble)
        for private in (*PRIVATE, str(self.root), str(Path.home()), Path.home().name, "~", "://"):
            self.assertNotIn(private.lower(), said.lower())
        return said

    def test_a_home_full_of_personal_details_leaves_none_when_all_is_well(self) -> None:
        said = self.report()
        self.assertIn("ok Rate them: you are signed in to Claude Code", said)
        self.assertIn("ok Draft a CV and letter: your master CV is filled in and the browser makes PDFs", said)
        self.assertIn("ok Run every day: the next run is planned and the board is watched", said)  # not when: a setting

    def test_a_home_full_of_personal_details_leaves_none_when_everything_is_wrong(self) -> None:
        private = "Marisol Quennell of Zandvoort"
        self.missing |= {"node", "pdftotext", "notify-send"}
        self.schedule_starts(self.home / "pinnace" / "src", str(self.home / "python3"))
        files.write_text(self.master, f"<h1>{private}</h1>")
        self.evidence.write_bytes(b"Marisol, caf\xe9")
        self.base = tracker.base_path(self.cfg)
        self.base.unlink()
        self.stop_watcher(NOW - timedelta(hours=3))
        self.cfg |= {"ai_provider": "openai-compatible", "ai_url": "https://marisol:fake-key@quennell.example/v1"}
        self.cfg |= {"draft_provider": "codex"}
        problem = status.Problem("Setup", f"{private} has a step left.", f"Move {self.home}.")
        with (
            mock.patch.dict(os.environ, {"DISPLAY": ":0", "ANTHROPIC_API_KEY": "fake-key-corvette"}),
            mock.patch.object(run, "reachable", return_value=False),
            mock.patch.object(ai_program, "find", side_effect=ai.Failed(ai.Fault.MISSING, f"no codex in {self.home}")),
            mock.patch.object(render, "browser", return_value=str(self.home / "chrome")),
            mock.patch.object(render, "to_pdf", side_effect=render.RenderError(f"cannot read {self.home}")),
            mock.patch.object(files, "overrides", return_value=["prompts/review.md"]),
            mock.patch.object(files, "prompt_problems", return_value=[private]),
            mock.patch.object(files, "read_env", return_value=({"ANTHROPIC_API_KEY": "fake-key-corvette"}, [])),
            mock.patch.object(schedule, "cron_runs", return_value=[f"0 7 * * * {self.home}/rolecrawl run"]),
            mock.patch.object(doctor, "can_write", return_value=False),
            mock.patch.object(work_marks, "long_run", return_value=(NOW.timestamp() - 90_000, 4711)),
        ):
            for groups in ((self.cfg, [problem]), (self.cfg, [])):
                said = self.report(groups)
            screen, _ = self.doctor(trouble=(self.cfg, [problem]))
        for there in ("Marisol", "Tamsin", "Halyard", "pinnace"):
            self.assertIn(there, screen)  # as each is there to be left out
        self.assertGreaterEqual(said.count("\n  x "), 9, said)

    def test_a_vault_or_files_that_are_gone_and_a_full_disk_leave_no_name_either(self) -> None:
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(total=1, free=1)):
            self.assertIn("the disk with your vault is full", self.report())
        self.cfg |= {"vault": self.home / "Oxbow", "evidence_file": str(self.home / "Oxbow.md")}
        self.cfg |= {"tracker_dir": self.home / "Oxbow", "roles_dir": self.home / "Oxbow" / "Roles"}
        self.cfg["master_cv_path"] = self.home / "Oxbow.html"
        self.assertIn("your vault is away, or cannot be used", self.report())

    def test_mistakes_in_the_settings_leave_no_value_and_no_name_you_made_up(self) -> None:
        for text in (
            'marisol = 1\nsalary_floor = "91234 for Marisol"\nwork_setup = ["Oxbow"]\n',
            "name = Marisol Quennell\n",
        ):
            with self.subTest(text):
                files.write_text(self.config, text)
                self.assertIn("your settings have a mistake", self.report(status.trouble()))

    def test_every_word_of_a_report_is_rolecrawls_own_in_the_code_too(self) -> None:
        """A check's `text` is put together from words of rolecrawl's own: nothing here can put a path or a value in it."""
        source = (files.SHIPPED / "doctor.py").read_text(encoding="utf-8")
        for call in re.findall(r"Check\(\s*[A-Z_]+[^,]*,\s*(f?\"(?:[^\"\\]|\\.)*\")", source):
            with self.subTest(call):
                self.assertNotRegex(call, r"\{(?:ui\.short|e\b|path|folder|cfg|p\.|plan|status\.|str\()")

    def test_it_says_which_rolecrawl_system_and_python_it_is(self) -> None:
        first = self.report().splitlines()[0]
        self.assertRegex(first, r"^rolecrawl \d+\.\d+\.\d+ \((a clone|installed)\), Fedora Linux 45, Python 3\.")

    def test_the_bug_report_form_asks_for_it(self) -> None:
        form = (files.ROOT / ".github" / "ISSUE_TEMPLATE" / "bug-report.yml").read_text(encoding="utf-8")
        self.assertIn("doctor --report", form)


class AtTheEndOfSetup(Fixture):
    """`init` ends with the same checks, and stops only for what it is there to put right."""

    def first(self, change: Callable[[], object] = lambda: None) -> list[str]:
        change()
        with contextlib.redirect_stderr(io.StringIO()) as shown:
            found = doctor.at_the_end_of_init(self.cfg)
        self.shown = shown.getvalue()
        self.assertIn("Run every day", self.shown)
        return found

    def test_a_new_setup_with_files_still_to_fill_in_stops_for_nothing(self) -> None:
        def as_init_leaves_it() -> None:
            for template, at in (("templates/Evidence.md", self.evidence), ("templates/master-cv.html", self.master)):
                files.write_text(at, files.find(template).read_text(encoding="utf-8"))

        self.assertEqual(self.first(as_init_leaves_it), [])
        self.assertNotIn("template", self.shown)  # its next steps say to fill them in

    def test_being_offline_or_signed_out_stops_no_setup(self) -> None:
        self.claude_says('{"loggedIn": false}')
        with mock.patch.object(run, "reachable", return_value=False):
            self.assertEqual(self.first(), [])
        self.assertIn("signed out", self.shown)

    def test_a_missing_program_that_rates_the_adverts_does(self) -> None:
        self.assertEqual(self.first(lambda: self.missing.add("claude")), ["Claude Code"])

    def test_a_watcher_that_was_just_started_gets_a_moment_to_begin(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        begins = iter([False, False, True])

        def begin() -> bool:
            if going := next(begins, True):
                self.work = self.work or work_marks.start_work("watcher")
            return going

        with (
            mock.patch.object(schedule, "watcher_installed", return_value=True),
            mock.patch.object(schedule, "at_work", side_effect=begin),
            mock.patch("time.sleep"),
        ):
            self.assertEqual(self.first(), [])
        self.assertNotIn("has stopped", self.shown)

    def test_in_the_container_the_watcher_starts_after_setup(self) -> None:
        self.not_scheduled()
        self.system = NOTHING_SET_UP._replace(watcher=True)
        with (
            mock.patch.object(systems, "in_image", return_value=True),
            contextlib.redirect_stderr(io.StringIO()) as out,
        ):
            self.assertEqual(doctor.at_the_end_of_init(self.cfg), [])
        self.assertNotIn("has stopped", out.getvalue())


class NamedByStatus(unittest.TestCase):
    def test_status_names_doctor_only_when_something_needs_you(self) -> None:
        for problems, named in (([status.Problem("Setup", "Not set up.", "Run init.")], True), ([], False)):
            out = io.StringIO()
            with self.subTest(named), contextlib.redirect_stdout(out), ui.result():
                status.show(None, None, problems)
            self.assertEqual("doctor" in out.getvalue(), named)


class OwnWords(unittest.TestCase):
    def test_a_setting_is_named_only_when_rolecrawl_has_one_of_that_name(self) -> None:
        self.assertIn("salary_floor", settings.SETTINGS)
        mistakes = ("salary_floor: 'x' should be a number", "marisol: not a setting")
        self.assertEqual(doctor.in_which(mistakes), ", in salary_floor")
        self.assertEqual(doctor.in_which(mistakes[1:]), "")

    def test_a_sentence_that_follows_a_group_begins_in_lower_case_but_for_a_name(self) -> None:
        self.assertEqual(doctor.mid("Your vault is not at ~/Notes."), "your vault is not at ~/Notes")
        self.assertEqual(doctor.mid("Claude is signed out."), "Claude is signed out")


if __name__ == "__main__":
    unittest.main()
