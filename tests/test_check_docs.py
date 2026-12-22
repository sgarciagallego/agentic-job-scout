"""Tests for check_docs.py: the rules every application is checked against."""

from __future__ import annotations

import unittest

from .support import CFG


class ApplicationRules(unittest.TestCase):
    """The rules check_docs applies to every application, whoever's it is."""

    def test_a_letter_never_asks_about_location(self) -> None:
        from rolecrawl.check_docs import own_rules

        asks = (
            "One thing to check first.\nI'm in the UK, so could you tell me whether a UK-based\nengineer is possible?"
        )
        self.assertEqual(len(own_rules("Cover letter", asks)[0]), 1)
        self.assertEqual(len(own_rules("Cover letter", "First, a question about location. I live in Leeds.")[0]), 1)
        fine = "I'm based in Leeds and set up for remote work. Could we talk about your design system?"
        self.assertEqual(own_rules("Cover letter", fine), ([], []))
        self.assertEqual(own_rules("CV", asks), ([], []))  # the rule is for letters

    def test_the_cv_states_your_right_to_work(self) -> None:
        from rolecrawl.check_docs import own_rules

        rtw = "Full right to work in the UK"
        self.assertEqual(own_rules("CV", "Summary\nFull right to work\nin the UK.", rtw), ([], []))
        self.assertEqual(len(own_rules("CV", "Summary\nFrontend engineer.", rtw)[1]), 1)
        self.assertEqual(own_rules("CV", "Summary\nFrontend engineer.", ""), ([], []))  # not set: not checked

    def test_a_missing_right_to_work_is_reported_by_the_settings_name_not_its_value(self) -> None:
        from rolecrawl.check_docs import own_rules

        warning = own_rules("CV", "Summary\nFrontend engineer.", "Full right to work in the UK")[1][0]
        self.assertIn("right_to_work", warning)
        self.assertNotIn("Full right to work in the UK", warning)

    def test_a_page_count_failure_is_plain_and_a_rule_quoting_the_letter_is_not(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs
        from rolecrawl.common import Plain

        with tempfile.TemporaryDirectory() as tmp:
            for doc in (f"{check_docs.NAME} - Acme", f"{check_docs.NAME} - Cover letter (Acme)"):
                for suffix in (".html", ".pdf"):
                    (Path(tmp) / (doc + suffix)).write_text("x", encoding="utf-8")
            with (
                mock.patch.object(check_docs, "pdf", return_value=(3, "Could I work remotely from Leeds?")),
                mock.patch.object(check_docs, "check_folder", return_value={}),
                mock.patch.object(check_docs, "PROSE", None),
                mock.patch.dict(check_docs._cfg, {"cv_pages": 2, "letter_pages": 1, "doc_bans": []}),
            ):
                bad, _ = check_docs.check(Path(tmp))
        plain = [b for b in bad if isinstance(b, Plain)]
        self.assertEqual(plain, ["CV: 3 pages, expected 2", "Cover letter: 3 pages, expected 1"])
        quoting = [b for b in bad if "Leeds" in b]
        self.assertTrue(quoting, bad)
        self.assertFalse(any(isinstance(b, Plain) for b in quoting))

    def test_an_adverts_number_fails_the_cv_and_only_warns_in_a_letter_quoting_the_employer(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs, verify_claims
        from rolecrawl.common import Plain

        advert = "Our best hires have cut page load times by 47%. Join a team of 300 engineers."
        with tempfile.TemporaryDirectory() as tmp:
            cv, letter = Path(tmp, f"{check_docs.NAME} - Acme"), Path(tmp, f"{check_docs.NAME} - Cover letter (Acme)")
            cv.with_suffix(".html").write_text("<ul><li>Cut page load times by 47%.</li></ul>", encoding="utf-8")
            letter.with_suffix(".html").write_text("<p>Your team of 300 engineers is growing.</p>", encoding="utf-8")
            for doc in (cv, letter):
                doc.with_suffix(".pdf").write_text("x", encoding="utf-8")
            with (
                mock.patch.object(check_docs, "pdf", return_value=(1, "")),
                mock.patch.object(verify_claims, "sources", return_value=("Built React sites.", advert)),
                mock.patch.object(check_docs, "PROSE", None),
                mock.patch.dict(check_docs._cfg, {"cv_pages": 1, "letter_pages": 1, "doc_bans": []}),
                mock.patch.dict(verify_claims._cfg, {"claim_rules": []}),
            ):
                bad, warn = check_docs.check(Path(tmp))
        # "CV:" sends the failure back to the CV's writer; the letter's line is only to reread.
        self.assertEqual([b.split(" comes")[0] for b in bad], ["CV: number 47"])
        self.assertIn("remove it or use a figure from your evidence", bad[0])
        self.assertEqual([w.split(" comes")[0] for w in warn], ["Cover letter: number 300"])
        self.assertFalse(any(isinstance(x, Plain) for x in bad + warn))  # they quote the draft: never in an alert
        self.assertNotIn("best hires", " ".join(bad + warn))

    def test_the_prose_check_is_found_whichever_marketplace_installed_it(self) -> None:
        import tempfile
        from pathlib import Path

        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            script = "skills/technical-storyteller-write/scripts/prose-check.mjs"
            for market, version in (("someone", "1.9.0"), ("another", "1.10.0")):
                path = Path(tmp, market, "technical-storyteller", version, script)
                path.parent.mkdir(parents=True)
                path.write_text("", encoding="utf-8")
            found = check_docs.installed_prose_checks(Path(tmp))
        self.assertEqual(len(found), 2)
        self.assertIn(
            "/another/technical-storyteller/1.10.0/", Path(found[-1]).as_posix()
        )  # the newest version is used

    def test_research_reads_your_own_words(self) -> None:
        from rolecrawl.research import about_you

        mine = about_you(CFG | {"elevator_pitch": "I build calm software.", "personal_interests": ["chess", "running"]})
        self.assertIn("I build calm software.", mine)
        self.assertIn("chess, running", mine)
        self.assertNotIn("What matters", mine)  # no values given, so no empty line for them
        empty = CFG | {"elevator_pitch": "", "personal_values": [], "personal_interests": []}
        self.assertIn("None given", about_you(empty))


class MissingTools(unittest.TestCase):
    """A tool the check needs that isn't installed is a stop that says how to install it, not a crash."""

    def test_a_missing_pdf_tool_stops_with_how_to_install_poppler(self) -> None:
        from unittest import mock

        from rolecrawl import check_docs

        gone = FileNotFoundError(2, "No such file or directory", "pdfinfo")
        with mock.patch("subprocess.run", side_effect=gone), self.assertRaises(SystemExit) as stop:
            check_docs.pdf("CV.pdf")
        self.assertIsInstance(stop.exception.code, str)
        self.assertIn("poppler", str(stop.exception.code))

    def test_missing_node_stops_with_how_to_install_it_and_leaves_no_letter_text_behind(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs

        gone = FileNotFoundError(2, "No such file or directory", "node")
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(tempfile, "tempdir", tmp),
                mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
                mock.patch("subprocess.run", side_effect=gone),
                self.assertRaises(SystemExit) as stop,
            ):
                check_docs.prose_check(["Dear Acme,", "I build calm software."])
            self.assertEqual(list(Path(tmp).iterdir()), [])  # the letter's text isn't left in the temp folder
        self.assertIsInstance(stop.exception.code, str)
        self.assertIn("Node.js", str(stop.exception.code))

    def test_the_prose_check_finds_the_node_nvm_installed_as_a_scheduled_run_does(self) -> None:
        from unittest import mock

        from rolecrawl import check_docs, llm

        done = mock.MagicMock(stdout="")
        with (
            mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
            mock.patch("subprocess.run", return_value=done) as run,
        ):
            check_docs.prose_check(["Dear Acme,"])
        self.assertEqual(run.call_args.kwargs.get("env"), llm.ENV)  # the watcher's bare PATH plus nvm's Node


class ClaimsOption(unittest.TestCase):
    """check --claims is the claim check alone, and claims still works as its deprecated alias (decision 0009)."""

    EVIDENCE = "## Work\nMoved 1,200 product pages to the new templates.\n"

    def application(self, tmp: str, pages: str) -> None:
        """A fictional application folder whose CV claims `pages` product pages moved."""
        from pathlib import Path

        from rolecrawl import verify_claims

        folder = Path(tmp) / "apps" / "Acme, Frontend Engineer"
        folder.mkdir(parents=True)
        (folder / f"{verify_claims.NAME} - Acme.html").write_text(
            f"<p>I moved {pages} product pages.</p>", encoding="utf-8"
        )
        (Path(tmp) / "Evidence.md").write_text(self.EVIDENCE, encoding="utf-8")

    def run_command(self, tmp: str, *argv: str) -> tuple[object, str, str]:
        """The exit code, stdout and stderr of rolecrawl with `argv`, against the application in `tmp`."""
        import contextlib
        import io
        import os
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs, cli, relocate, restructure, verify_claims

        out, err = io.StringIO(), io.StringIO()
        cfg = {**verify_claims._cfg, "roles_dir": Path(tmp) / "roles", "claim_rules": []}
        with (
            mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl", "NO_COLOR": "1"}),
            mock.patch("sys.argv", ["rolecrawl"]),
            mock.patch.object(relocate, "pending", return_value=False),
            mock.patch.object(restructure, "pending_now", return_value=False),
            mock.patch.object(check_docs, "APPS", Path(tmp) / "apps"),
            mock.patch.object(verify_claims, "_cfg", cfg),
            mock.patch.object(verify_claims, "EVIDENCE", Path(tmp) / "Evidence.md"),
            mock.patch.object(verify_claims, "MASTER", None),
            mock.patch.object(check_docs, "check", side_effect=AssertionError("the full check ran")),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            cli.main(list(argv))
        return stop.exception.code, out.getvalue(), err.getvalue()

    def test_check_claims_gives_what_claims_gives_for_a_passing_and_a_failing_application(self) -> None:
        import tempfile

        for pages, code in (("1,200", 0), ("900", 1)):
            with self.subTest(pages=pages), tempfile.TemporaryDirectory() as tmp:
                self.application(tmp, pages)
                option = self.run_command(tmp, "check", "--claims", "Acme")
                alias = self.run_command(tmp, "claims", "Acme")
            self.assertEqual(option[0], code)
            self.assertEqual(alias[:2], option[:2])
            self.assertIn("Acme, Frontend Engineer", option[1])
            self.assertEqual(option[2], "")  # the option prints no warning

    def test_claims_warns_once_on_stderr_and_adds_nothing_to_stdout(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            self.application(tmp, "1,200")
            _, out, err = self.run_command(tmp, "claims", "Acme")
            option_out = self.run_command(tmp, "check", "--claims", "Acme")[1]
        self.assertEqual(out, option_out)
        self.assertNotIn("eprecated", out)
        self.assertEqual(
            err, "  ! Deprecated: use rolecrawl check --claims instead. rolecrawl claims is removed in 5.0.0.\n"
        )

    def test_claims_help_says_what_replaces_it_and_prints_no_warning(self) -> None:
        import tempfile

        for spelling in ("-h", "-hh", "--he"):
            with self.subTest(spelling=spelling), tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(self.run_command(tmp, "claims", spelling)[2], "")
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = self.run_command(tmp, "claims", "--help")
        self.assertEqual(code, 0)
        self.assertIn("\nDeprecated: use rolecrawl check --claims instead. rolecrawl claims is removed in 5.0.0.", out)
        self.assertEqual(err, "")

    def test_check_help_offers_the_claim_check_alone(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            code, out, _ = self.run_command(tmp, "check", "--help")
        self.assertEqual(code, 0)
        self.assertIn("--claims", out)
        self.assertIn("only the claim check", out)

    def test_the_command_list_leaves_claims_out(self) -> None:
        import contextlib
        import io
        import os
        from unittest import mock

        from rolecrawl import cli

        for argv in ([], ["--help"]):
            out = io.StringIO()
            with (
                self.subTest(argv=argv),
                mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl", "NO_COLOR": "1"}),
                contextlib.redirect_stdout(out),
            ):
                cli.main(argv)
            self.assertIn("\n  check ", out.getvalue())
            self.assertNotIn("claims", out.getvalue())

    def test_a_check_with_no_role_is_a_usage_error_with_or_without_claims(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            for argv in (["check", "--claims"], ["claims"], ["check"]):
                with self.subTest(argv=argv):
                    code, out, err = self.run_command(tmp, *argv)
                    self.assertEqual(code, 2)
                    self.assertEqual(out, "")
                    self.assertIn("following arguments are required: role", err.lower())


class Command(unittest.TestCase):
    def test_the_report_is_on_stdout_and_the_exit_code_says_whether_it_passed(self) -> None:
        import contextlib
        import io
        import os
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs

        for bad, code in (([], 0), (["CV: two pages"], 1)):
            out, err = io.StringIO(), io.StringIO()
            with (
                self.subTest(bad=bad),
                mock.patch.object(check_docs, "find", return_value=Path("Acme, Engineer, Remote")),
                mock.patch.object(check_docs, "check", return_value=(bad, [])),
                mock.patch("rolecrawl.roles.refresh_documents"),
                mock.patch("sys.argv", ["check", "Acme"]),
                mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
                self.assertRaises(SystemExit) as stop,
            ):
                check_docs.main()
            self.assertEqual(stop.exception.code, code)
            self.assertIn("Acme, Engineer, Remote", out.getvalue())
            self.assertEqual(err.getvalue(), "")

    def test_check_claims_puts_its_report_on_stdout_and_a_warning_said_while_checking_on_stderr(self) -> None:
        import contextlib
        import io
        import os
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs, ui, verify_claims

        def checking(_folder: Path) -> dict[str, tuple[list[str], list[str]]]:
            ui.warn("secrets.toml can be read by other users")  # as render.secrets warns, mid-check
            return {"CV.html": (["9 years of Rust"], [])}

        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(check_docs, "find", return_value=Path("Acme, Engineer, Remote")),
            mock.patch.object(verify_claims, "check_folder", side_effect=checking),
            mock.patch("sys.argv", ["check", "--claims", "Acme"]),
            mock.patch.dict(os.environ, {"NO_COLOR": "1"}),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
            self.assertRaises(SystemExit) as stop,
        ):
            check_docs.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("9 years of Rust", out.getvalue())
        self.assertNotIn("other users", out.getvalue())
        self.assertIn("other users", err.getvalue())
