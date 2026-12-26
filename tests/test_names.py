"""Tests for the names a user meets: what the board, the help, the result lines and the alerts say.

`WhatAUserSees` pins them as they were before the names moved into one table (decision 0009), so a
refactor of where a name is typed cannot change what a user reads. The pinned copies are in
tests/pinned/. A deliberate change to one of them updates its pinned copy in the same commit.
"""

from __future__ import annotations

import contextlib
import copy
import importlib
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    add,
    ai,
    cli,
    draft,
    files,
    llm,
    names,
    notify,
    publish,
    restore,
    run,
    settings,
    status,
    tracker,
    ui,
    watch,
)
from rolecrawl.names import plain

from .support import CFG
from .test_documentation import outside_code, shipped_messages

PINNED = Path(__file__).parent / "pinned"


def parser_of(start: Any, prog: str) -> dict[str, Any]:
    """What a command's --help is made of, by the words this project writes, not argparse's layout.

    The description, the examples and each option's flags, metavar and help, captured from the
    parser `start` builds. argparse lays these out differently from one Python version to the next.
    """
    real, built = ui.parser, []

    def capturing(*args: Any, **kwargs: Any) -> Any:
        parser = real(*args, **kwargs)
        built.append(parser)
        parser.parse_args = mock.Mock(side_effect=SystemExit(0))  # type: ignore[method-assign]
        return parser

    env = {"ROLECRAWL_PROG": prog, "ROLECRAWL_PROGRAM": "rolecrawl", "NO_COLOR": "1"}
    with mock.patch.object(ui, "parser", capturing), mock.patch.dict(os.environ, env), contextlib.suppress(SystemExit):
        start()
    p = built[0]
    return {
        "prog": p.prog,
        "description": p.description,
        "epilog": p.epilog,
        "actions": [
            [a.option_strings, a.metavar, a.help, str(a.nargs)] for a in p._actions if "--help" not in a.option_strings
        ],
    }


def helps() -> dict[str, Any]:
    return {
        "add": parser_of(add.options, "rolecrawl add"),
        "watch": parser_of(watch.main, "rolecrawl watch"),
        "restore": parser_of(restore.main, "rolecrawl restore"),
    }


def result_lines() -> list[str]:
    """What rolecrawl add prints on stdout for each outcome, without colour."""
    out = io.StringIO()
    with mock.patch.dict(os.environ, {"NO_COLOR": "1"}), contextlib.redirect_stdout(out):
        for word in (add.ADDED, add.TRACKED, add.WOULD_ADD, add.FAILED, add.SKIPPED):
            add.result_line(word, "https://jobs.example.com/acme/123")
    return out.getvalue().splitlines()


def alerts(roles: Path) -> list[list[str]]:
    """Every alert the watcher and an unattended run send, as (title, message), from fixed inputs."""
    cfg = CFG | {"roles_dir": roles, "tracker_dir": roles.parent}
    sent: list[list[str]] = []
    with mock.patch.object(notify, "post", lambda _cfg, title, message: sent.append([title, message])):
        w = watch.Watcher(cfg)
        try:
            for kind, fault in ((watch.DRAFTS, ai.Fault.LIMIT), (watch.ADDS, ai.Fault.SIGNED_OUT)):
                ask = ai.Ask(rules="", prompt="", model="opus")
                failed = ai.Failed(fault, "You've hit your limit · resets 3:45pm")
                w.wait_for_claude(kind, llm.explained(ai.PROVIDERS["claude-code"], failed, ask).why)
            w.wait_for_claude(watch.DRAFTS, llm.CallLimitError(200).why, for_the_day=True)
            w.wait_to_add("research.md has a mistake in its front matter.")
            for why in (watch.NO_LINK, add.REVIEW_FAILED):  # each by itself, then two with one reason
                w.tell_failed(roles / "Acme.md", why)
                w.tell_not_added()
            w.keep_not_added(dict.fromkeys(("Acme", "Bolt"), names.short(watch.NO_LINK)))
            w.tell_not_added()
            ended: Future[draft.Outcome] = Future()
            ended.set_result(
                draft.Outcome(
                    bad=[plain("Cover letter", "{} pages", 2, 1, short="{what} has {} pages, and may have {}")]
                )
            )
            w.drafting["Acme, Engineer"] = ended
            w.finished()
            index = roles / "Bolt, Engineer" / "Index.md"
            index.parent.mkdir(parents=True)
            index.write_text("---\nstatus: Shortlisted\n---\n", encoding="utf-8")
            os.utime(index, (time.time() - 60, time.time() - 60))
            with mock.patch.object(watch, "frontmatter", side_effect=ValueError("broken")):
                w.look()
        finally:
            w.pool.shutdown()
            w.add_pool.shutdown()
    with (
        mock.patch.object(run, "attended", return_value=False),
        mock.patch.object(run, "config", return_value=cfg),
        mock.patch.object(run, "write_status"),
        mock.patch.object(notify, "heartbeat"),
        mock.patch.object(notify, "post", lambda _cfg, title, message: sent.append([title, message])),
    ):
        run.report_stop("research.md has a mistake in its front matter.\nmore detail")
        with mock.patch("socket.create_connection", side_effect=OSError):
            run.report_stop(run.network_problem(patient=False))
        notify.new_roles(cfg, 4, 2)
        notify.drafts_ready(cfg, ["Acme, Engineer"])
        notify.drafts_ready(cfg, ["Acme, Engineer", "Bolt, Engineer"])
    return sent


def waiting_line(tracker_dir: Path) -> str:
    """The line of Status.md that says why drafting and adding wait."""
    note = status.write_watcher_status(
        CFG | {"tracker_dir": tracker_dir / "waiting"}, "2026-12-21 10:00", [], "Claude cannot be reached."
    )
    return next(line for line in note.read_text(encoding="utf-8").splitlines() if "waiting" in line)


def fixed_words() -> dict[str, str]:
    """The watcher's fixed reasons, which name a card field and a column."""
    return {"NO_LINK": watch.NO_LINK, "PASTE": watch.PASTE, "BUSY_TOO_LONG": watch.BUSY_TOO_LONG}


def everything(where: Path) -> dict[str, Any]:
    """Everything pinned that is not a file of its own."""
    (where / "Roles").mkdir()
    with contextlib.redirect_stderr(io.StringIO()):
        sent = alerts(where / "Roles")
    return {
        "help": helps(),
        "result lines": result_lines(),
        "alerts": sent,
        "waiting line": waiting_line(where),
        "fixed words": fixed_words(),
        "statuses": tracker.STATUSES,
    }


def pin() -> None:
    """Write the pinned copies from the code as it is: python3 -c 'import tests.test_names as t; t.pin()'."""
    PINNED.mkdir(exist_ok=True)
    (PINNED / "base-pounds.base").write_text(tracker.base_for(CFG), encoding="utf-8")
    (PINNED / "base-dollars.base").write_text(tracker.base_yaml("Jobs/Roles", "$"), encoding="utf-8")
    (PINNED / "job-tracker.css").write_text(
        files.find("templates/job-tracker.css").read_text(encoding="utf-8"), encoding="utf-8"
    )
    with tempfile.TemporaryDirectory() as tmp:
        text = json.dumps(everything(Path(tmp)), indent=2, ensure_ascii=False)
    (PINNED / "what-a-user-sees.json").write_text(text + "\n", encoding="utf-8")


class Reasons(unittest.TestCase):
    """The one way to give a reason a short form for an alert (decision 0059)."""

    def test_a_reason_reads_as_its_long_text_everywhere_and_an_alert_asks_for_the_short_one(self) -> None:
        why = names.Reason("The disk is full, so this stopped.", "The disk is full.")
        self.assertEqual((why, f"{why}", json.loads(json.dumps(why))), ("The disk is full, so this stopped.",) * 3)
        self.assertEqual(names.short(why), "The disk is full.")
        self.assertEqual(names.short(copy.deepcopy(why)), "The disk is full.")

    def test_without_a_short_form_an_alert_has_the_words_given_instead_or_the_text_itself(self) -> None:
        for why in ("It stopped.", names.Reason("It stopped."), f"{names.Reason('It stopped.', 'No.')}"):
            self.assertEqual((names.short(why, "See the log."), names.short(why)), ("See the log.", "It stopped."))


class WhatAUserSees(unittest.TestCase):
    """The base file, the CSS, the help, the result lines and the alerts are as they were pinned."""

    def test_the_base_file_is_byte_for_byte_as_pinned(self) -> None:
        self.assertEqual(tracker.base_for(CFG), (PINNED / "base-pounds.base").read_text(encoding="utf-8"))
        self.assertEqual(
            tracker.base_yaml("Jobs/Roles", "$"), (PINNED / "base-dollars.base").read_text(encoding="utf-8")
        )

    def test_the_css_snippet_is_byte_for_byte_as_pinned(self) -> None:
        css = files.find("templates/job-tracker.css").read_bytes()
        self.assertEqual(css, (PINNED / "job-tracker.css").read_bytes())

    def test_help_results_alerts_and_fixed_words_are_as_pinned(self) -> None:
        pinned = json.loads((PINNED / "what-a-user-sees.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            now = json.loads(json.dumps(everything(Path(tmp))))
        for part in pinned:
            with self.subTest(part=part):
                self.assertEqual(now[part], pinned[part])


class OneWordForAnAdvert(unittest.TestCase):
    """What a user reads calls an advert an advert, never a listing or a posting (documentation.md, Names)."""

    OTHER = re.compile(r"\b(listings?|postings?)\b", re.IGNORECASE)

    def test_no_commands_help_says_listing_or_posting(self) -> None:
        for name, (module, function, about) in cli.COMMANDS.items():
            with self.subTest(name):
                start = getattr(importlib.import_module(f"rolecrawl.{module}"), function)
                self.assertNotRegex(about, self.OTHER)
                self.assertNotRegex(json.dumps(parser_of(start, f"rolecrawl {name}")), self.OTHER)

    def test_no_settings_help_says_listing_or_posting(self) -> None:
        for name, setting in settings.SETTINGS.items():
            with self.subTest(name):
                self.assertNotRegex(setting.help, self.OTHER)

    def test_a_run_that_reads_too_little_counts_adverts(self) -> None:
        with (
            mock.patch.object(run, "collect", return_value=([], {"a": {"ok": False}})),
            mock.patch.object(run, "tracked_boards", return_value=[]),
            mock.patch.object(run, "watchlist_boards", return_value=[]),
            self.assertRaisesRegex(SystemExit, "No advert came in: 1 of 1 job boards gave no answer"),
        ):
            run.collect_listings(CFG, None)

    def test_the_run_notes_sources_table_counts_adverts(self) -> None:
        health = {"by_kind": {"ashby": [1, 2, 0]}, "went_empty": [], "down": [], "boards": 1}
        self.assertIn("| Source | Checked | Adverts | Not read |", publish.source_lines(health))

    def test_a_roles_note_calls_the_employers_own_advert_an_advert(self) -> None:
        from tests.test_publish import reviewed

        for extra in ({"via": "Remotive"}, {"board_only": True}):
            with self.subTest(extra):
                self.assertNotRegex(" ".join(publish.to_check(reviewed(age=120, **extra))), self.OTHER)

    def test_the_file_with_every_view_is_the_tracker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = CFG | {"vault": tmp, "tracker_dir": Path(tmp)}
            for name in (tracker.BASE, tracker.EARLIER_BASE):
                (Path(tmp) / name).write_text(tracker.base_for(cfg), encoding="utf-8")
            said = io.StringIO()
            with (
                mock.patch.object(tracker, "config", return_value=cfg),
                mock.patch.object(sys, "argv", ["tracker"]),
                contextlib.redirect_stderr(said),
            ):
                tracker.main()
        words = " ".join(said.getvalue().split())
        self.assertIn("Tracker.base is the tracker.", words)
        self.assertNotIn("the board and its views", words)


class WordsOfTheCodeAlone(unittest.TestCase):
    """The gate and publish are modules. What a user reads says "the rules", and that a role is added."""

    WORDS = re.compile(r"\b(the gate|gate's|gate|publish)\b", re.I)

    def test_no_message_and_no_help_says_them(self) -> None:
        said = [(where, line, text) for where, line, text in shipped_messages() if " " in text]
        self.assertEqual([hit for hit in said if self.WORDS.search(hit[2])], [])

    def test_no_page_for_users_names_the_gate(self) -> None:
        for page in (files.ROOT / "README.md", *sorted((files.ROOT / "docs").glob("*.md"))):
            text = re.sub(r"`[^`]*`|<a id=[^>]*>|\]\([^)]*\)", "", outside_code(page.read_text(encoding="utf-8")))
            with self.subTest(page=page.name):
                self.assertEqual(re.findall(r"(?i)[^.|]*\bgate\b[^.|]*", text), [], 'write "the rules"')


class TheCommandList(unittest.TestCase):
    """rolecrawl --help groups its commands by when you need them."""

    def test_each_command_is_in_one_group_and_a_deprecated_one_in_none(self) -> None:
        listed = [name for group in cli.GROUPS.values() for name in group]
        self.assertEqual(sorted(listed), sorted(name for name in cli.COMMANDS if name not in cli.DEPRECATED))

    def test_seeing_it_setting_up_and_the_first_run_come_first(self) -> None:
        self.assertEqual(next(iter(cli.GROUPS.values()))[:3], ("demo", "init", "run"))

    def test_the_help_has_each_group_under_its_heading_with_the_names_in_line(self) -> None:
        with mock.patch.dict(os.environ, {"NO_COLOR": "1", "COLUMNS": "80"}):
            lines = cli.usage().splitlines()
        for heading, group in cli.GROUPS.items():
            at = lines.index(f"{heading}:")
            under = lines[at + 1 : lines.index("", at)]
            with self.subTest(heading=heading):
                self.assertEqual([line.split()[0] for line in under if line[2] != " "], list(group))
                self.assertEqual({len(line) - len(line[13:].lstrip()) for line in under}, {13})


class HowLongADraftTakes(unittest.TestCase):
    """The time is written in names.py for the messages, and by hand in the two pages that lead to a first draft."""

    TIME = re.compile(r"\d+ to \d+ minutes")

    def test_the_readme_and_applications_say_the_time_that_the_messages_say(self) -> None:
        for page in ("README.md", "docs/applications.md"):
            with self.subTest(page):
                text = (files.ROOT / page).read_text(encoding="utf-8")
                self.assertEqual(self.TIME.findall(text), [names.DRAFT_TAKES])

    def test_no_message_has_the_time_written_out_a_second_time(self) -> None:
        said = [(where, line) for where, line, text in shipped_messages() if self.TIME.search(text)]
        self.assertEqual([where for where, _ in said], ["names.py"], said)


class PlainFailures(unittest.TestCase):
    def test_a_plain_failure_takes_only_whole_numbers(self) -> None:
        self.assertEqual(names.plain("CV", "{} pages, expected at most {}", 3, 2), "CV: 3 pages, expected at most 2")
        self.assertIsInstance(names.plain("Cover letter", "no PDF next to the HTML"), names.Plain)
        few = names.plain("Cover letter", "{} pages", 2, 1, short="{what} has {} pages, and may have {}")
        self.assertEqual(
            few.short, "the cover letter has 2 pages, and may have 1. Its Application note says what to fix."
        )
        with self.assertRaises(TypeError):
            names.plain("CV", "{}", "a line of your letter")  # type: ignore[arg-type]  # the point of the test
