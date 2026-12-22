"""Tests for migrate.py's command: the plan is its result, and --dry-run is the preview it always was."""

from __future__ import annotations

import contextlib
import io
import os
import unittest
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import migrate
from tests.support import CFG


class Command(unittest.TestCase):
    MOVE: ClassVar[dict[str, Any]] = {
        "old": Path("Acme, Engineer.md"),
        "name": "Acme, Engineer, Remote",
        "skip": "",
        "docs_old": None,
        "docs_new": None,
    }

    def run_main(self, *argv: str) -> tuple[str, str]:
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(migrate, "config", return_value=CFG),
            mock.patch.object(migrate, "plan", return_value=[self.MOVE]),
            mock.patch.object(migrate, "relink", return_value=0),
            mock.patch("sys.argv", ["migrate", *argv]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            migrate.main()
        return out.getvalue(), err.getvalue()

    def test_the_plan_is_on_stdout_and_nothing_changed_on_stderr(self) -> None:
        for argv in ((), ("--dry-run",)):
            with self.subTest(argv=argv):
                out, err = self.run_main(*argv)
                self.assertIn("Acme, Engineer", out)
                self.assertIn("1 roles to move", out)
                self.assertIn("Nothing changed", err)
                self.assertNotIn("Acme", err)

    def test_apply_and_dry_run_together_is_a_usage_mistake(self) -> None:
        err = io.StringIO()
        with (
            mock.patch("sys.argv", ["migrate", "--apply", "--dry-run"]),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            migrate.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("opposite things", err.getvalue())


if __name__ == "__main__":
    unittest.main()
