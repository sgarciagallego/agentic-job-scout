"""Tests for discover.py: finding new companies in the employer registry."""

from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import discover


class Registry(unittest.TestCase):
    def test_a_failed_download_stops_with_what_to_check_and_leaves_no_folder_behind(self) -> None:
        for failure in (
            subprocess.CalledProcessError(128, ["git", "clone"], stderr=b"fatal: unable to access the repository\n"),
            FileNotFoundError(2, "No such file or directory", "git"),
            subprocess.TimeoutExpired(["git", "clone"], 600),
        ):
            with (
                self.subTest(type(failure).__name__),
                tempfile.TemporaryDirectory() as tmp,
            ):
                with (
                    mock.patch.object(tempfile, "tempdir", tmp),
                    mock.patch("subprocess.run", side_effect=failure) as run,
                    self.assertRaises(SystemExit) as stop,
                ):
                    discover.registry()
                self.assertEqual(list(Path(tmp).iterdir()), [])  # the half-made clone is gone
                self.assertNotIn("rm", [c.args[0][0] for c in run.call_args_list])  # removed by Python, not rm -rf
                self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
                self.assertIn("git", str(stop.exception.code))

    def test_a_registry_row_whose_slug_its_ats_could_never_have_is_left_out(self) -> None:
        rows = [
            {"ats": "recruitee", "board": "x.example/?", "name": "Elsewhere"},
            {"ats": "ashby", "board": "../x", "name": "Upward"},
            {"ats": "ashby", "board": "Vic.ai", "name": "Vic"},
            {"ats": "workday", "board": "acme/wd5/Careers", "name": "Acme"},
        ]

        def git(args: list[str], cwd: Path, **_: object) -> None:
            if args[1] == "sparse-checkout":
                folder = Path(cwd) / "employers/boards/mixed"
                folder.mkdir(parents=True)
                (folder / "rows.ndjson").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

        with mock.patch("subprocess.run", side_effect=git):
            found = discover.registry()
        self.assertEqual([r["slug"] for r in found], ["Vic.ai", "acme/wd5/Careers"])

    def test_a_saved_row_with_a_bad_slug_is_never_fetched(self) -> None:
        with (
            mock.patch.object(discover, "get_json") as get_json,
            mock.patch.object(discover, "board") as board,
            mock.patch.object(discover, "workday_search") as search,
        ):
            for entry in ({"ats": "greenhouse", "slug": "x/../y"}, {"ats": "recruitee", "slug": "x.example/?"}):
                with self.subTest(entry=entry):
                    self.assertIsNone(discover.light(entry, {"search_terms": ["engineer"]}))
        get_json.assert_not_called()
        board.assert_not_called()
        search.assert_not_called()
