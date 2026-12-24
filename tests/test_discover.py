"""Tests for discover.py: finding new companies in the employer registry."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import discover, files
from tests.support import CFG


class ShippedJobBoards(unittest.TestCase):
    def test_every_job_board_names_a_source_the_docs_credit_or_says_none_is_recorded(self) -> None:
        credits = (Path(__file__).parents[1] / "docs" / "data-sources.md").read_text(encoding="utf-8")
        boards = json.loads((files.SHIPPED / "data/companies.json").read_text(encoding="utf-8"))
        self.assertEqual([b for b in boards if not b.get("from")], [])
        for source in {b["from"] for b in boards}:
            with self.subTest(source):
                self.assertIn(source.split(" (")[0], credits)


class Registry(unittest.TestCase):
    def test_a_failed_download_stops_with_what_to_check_and_leaves_no_folder_behind(self) -> None:
        for failure in (
            subprocess.CalledProcessError(128, ["git", "clone"], stderr=b"fatal: unable to access the repository\n"),
            PermissionError(13, "Permission denied", "/usr/bin/git"),
            subprocess.TimeoutExpired(["git", "clone"], 600),
        ):
            with (
                self.subTest(type(failure).__name__),
                tempfile.TemporaryDirectory() as tmp,
            ):
                with (
                    mock.patch.object(tempfile, "tempdir", tmp),
                    mock.patch("shutil.which", return_value="/usr/bin/git"),
                    mock.patch("subprocess.run", side_effect=failure) as run,
                    self.assertRaises(SystemExit) as stop,
                ):
                    discover.registry()
                self.assertEqual(list(Path(tmp).iterdir()), [])  # the half-made clone is gone
                self.assertNotIn("rm", [c.args[0][0] for c in run.call_args_list])  # removed by Python, not rm -rf
                self.assertIsInstance(stop.exception.code, str)  # a message for you, not the crash report
                self.assertIn("git", str(stop.exception.code))

    def test_a_missing_git_stops_with_how_to_install_it_and_starts_nothing(self) -> None:
        with (
            mock.patch("shutil.which", return_value=None),
            mock.patch("subprocess.run") as run,
            self.assertRaises(SystemExit) as stop,
        ):
            discover.registry()
        run.assert_not_called()
        self.assertIn("needs git", str(stop.exception.code))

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

        with mock.patch("shutil.which", return_value="/usr/bin/git"), mock.patch("subprocess.run", side_effect=git):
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


class OddBoards(unittest.TestCase):
    def test_a_board_with_an_odd_advert_keeps_the_others_and_an_odd_answer_is_no_answer(self) -> None:
        good = {"title": "Engineer", "location": {"name": "Leeds"}, "locationsText": "Leeds"}
        odd: list[Any] = [None, 1, "x", {}, good | {"title": ["x"]}, good | {"location": "Leeds", "title": 7}]
        for ats, slug in (("greenhouse", "acme"), ("workday", "acme/wd5/Careers")):
            with (
                self.subTest(ats),
                mock.patch.object(discover, "get_json", return_value={"jobs": [*odd, good]}),
                mock.patch.object(discover, "workday_search", return_value=[*odd, good]),
            ):
                found = discover.light({"ats": ats, "slug": slug}, {"search_terms": ["engineer"]})
                assert found is not None
                self.assertEqual([(j["title"], j["loc"]) for j in found if j["title"]], [("Engineer", "Leeds")])
        for answer in ([1, 2], "x", 7, {"jobs": 7}, {"error": "x"}, None):
            with self.subTest(answer=answer), mock.patch.object(discover, "get_json", return_value=answer):
                self.assertIsNone(discover.light({"ats": "greenhouse", "slug": "acme"}, {}))


class Preview(unittest.TestCase):
    def test_dry_run_lists_each_board_it_would_add_on_stdout_and_saves_nothing(self) -> None:
        rows = [{"ats": "ashby", "slug": "acme"}, {"ats": "lever", "slug": "quiet"}]
        found = {"acme": [{"title": "Frontend Engineer", "loc": "United Kingdom (Remote)"}], "quiet": []}
        out, err = io.StringIO(), io.StringIO()
        registry_read_after: list[bool] = []

        def registry() -> list[dict[str, str]]:  # what had been said before the registry was read
            registry_read_after.append(any("looking for new companies" in m for m in said.output))
            return rows

        with (
            self.assertLogs("rolecrawl.discover", "INFO") as said,
            mock.patch.object(discover, "config", return_value=CFG),
            mock.patch.object(discover, "setup_logging"),
            mock.patch.object(discover, "cached_registry", side_effect=registry),
            mock.patch.object(discover, "load_companies", return_value=[]),
            mock.patch.object(discover, "load_state", return_value={}),
            mock.patch.object(discover, "light", side_effect=lambda r, _cfg: found[r["slug"]]),
            mock.patch.object(discover, "save_state") as saved,
            mock.patch.object(discover, "add_companies") as added,
            mock.patch("sys.argv", ["discover", "--dry-run"]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            discover.main()
        self.assertEqual(out.getvalue(), "ashby\tacme\tFrontend Engineer\n")
        self.assertEqual(registry_read_after, [True])
        saved.assert_not_called()
        added.assert_not_called()
