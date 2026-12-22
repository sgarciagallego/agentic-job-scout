"""Tests for the names a user meets: what the board, the help, the result lines and the alerts say.

`WhatAUserSees` pins them as they were before the names moved into one table (decision 0009), so a
refactor of where a name is typed cannot change what a user reads. The pinned copies are in
tests/pinned/. A deliberate change to one of them updates its pinned copy in the same commit.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import add, draft, files, notify, publish, run, tracker, ui, watch

from .support import CFG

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
        "restore": parser_of(watch.restore, "rolecrawl restore"),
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
    with mock.patch.object(notify, "send", lambda _cfg, title, message: sent.append([title, message])):
        w = watch.Watcher(cfg)
        try:
            w.wait_for_claude("Claude cannot be reached.")
            w.wait_to_add("Fill in Evidence.md first.")
            w.tell_failed(roles / "Acme.md", watch.NO_LINK)
            ended: Future[draft.Outcome] = Future()
            ended.set_result(draft.Outcome(bad=["Cover letter: 2 pages, expected 1"]))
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
        mock.patch.object(notify, "send", lambda _cfg, title, message: sent.append([title, message])),
    ):
        run.report_stop("the network is down.\nmore detail")
    return sent


def watcher_line(tracker_dir: Path) -> str:
    """The Watcher line of Status.md while drafting and adding wait."""
    publish.write_watcher_status(
        CFG | {"tracker_dir": tracker_dir}, "2026-12-21 10:00", [], "Claude cannot be reached."
    )
    return next(
        line for line in (tracker_dir / "Status.md").read_text(encoding="utf-8").splitlines() if "Watcher" in line
    )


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
        "watcher line": watcher_line(where),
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
