"""Tests for check_docs.py: the rules every application is checked against."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import ai_program, files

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

    ASKED = (
        "Could I work remotely from Leeds?",
        "Is the role remote?",
        "Is this role fully remote, or are there office days?",
        "Is it remote?",
        "Would the position be remote within Europe?",
        "Do you hire remote engineers?",
        "Do you have a remote work policy?",
        "Is the team remote-first?",
        "Is hybrid working an option?",
        "Is the job hybrid or remote?",
        "Could I work from home?",
        "How many days a week would I be in the office?",
        "Is there an office in Leeds?",
        "Where is your office?",
        "Where is the team based?",
        "Where are you based?",
        "Where would I be based day to day?",
        "Is the role based out of London?",
        "Would a UK-based engineer be possible?",
        "Where is the team located?",
        "Is my location a problem?",
        "Would I need to relocate?",
        "Do you sponsor visas?",
        "Do you sponsor?",
        "Which time zone does the team work in?",
        "Is my time zone a problem?",
    )
    UNSURE = (
        # about the writer's own terms, in words the phrases do not cover
        "Is the role London based?",
        "Is the position open to people located outside the UK?",
        "Are you flexible about location?",
        "Would remote be possible?",
        "Do you require being on site?",
        "Can the role be done remotely?",
        "Do you help with relocation?",
        "Could we talk about the commute?",
        "Is sponsorship available?",
        "Do I need a work permit?",
        "Do you check the right to work before the interview?",
        "How many hours of overlap do you need across time zones?",
        "How remote is the team?",
        # about the work itself
        "Which framework is the design system based on?",
        "Is the role based on a real project?",
        "Do you use token-based authentication?",
        "How does the app help nurses working remotely?",
        "Does the team use remote caching for builds?",
        "Is the app hybrid or native?",
        "Do people still export to Microsoft Office?",
        "How do you handle visa payments?",
        "How does the calendar handle time zones?",
    )

    def test_a_question_about_your_own_terms_fails_and_one_that_only_may_be_is_a_warning(self) -> None:
        from rolecrawl.check_docs import own_rules

        for asked, counts in ((self.ASKED, (1, 0)), (self.UNSURE, (0, 1))):
            for asks in asked:
                with self.subTest(asks):
                    bad, warn = own_rules("Cover letter", f"I build calm software. {asks}")
                    self.assertEqual((len(bad), len(warn)), counts)
        self.assertIn("read it again", own_rules("Cover letter", self.UNSURE[0])[1][0])

    def test_a_question_with_none_of_the_words_is_not_mentioned(self) -> None:
        from rolecrawl.check_docs import own_rules

        for asks in ("How do you allocate time for testing?", "Is the operation commutative?"):
            with self.subTest(asks):
                self.assertEqual(own_rules("Cover letter", asks), ([], []))

    def test_the_cv_states_your_right_to_work(self) -> None:
        from rolecrawl.check_docs import own_rules

        rtw = "Full right to work in the UK"
        self.assertEqual(own_rules("CV", "Summary\nFull right to work\nin the UK.", rtw), ([], []))
        self.assertEqual(len(own_rules("CV", "Summary\nFrontend engineer.", rtw)[1]), 1)
        self.assertEqual(own_rules("CV", "Summary\nFrontend engineer.", ""), ([], []))  # not set: not checked

    def test_a_cv_that_uses_your_settings_term_states_your_right_to_work(self) -> None:
        from rolecrawl.check_docs import own_rules

        full = "Full right to work in the country, no sponsorship needed"
        for setting, says, stated in (
            (full, "Available immediately, with the right to work in the UK.", True),
            (full, "Leeds, UK, full right to work in the UK", True),
            (full, "Baker with the full right\nto work in Ireland.", True),  # wrapped by the PDF
            (full, "Ran right to work checks for 40 new starters.", False),
            (full, "Checked right to work documents.", False),
            (full, "Ran right to work checks. I have the right to work in the UK.", True),
            (full, "UK citizen, no sponsorship required", True),  # any term the setting has
            (full, "Settled status", False),  # another term
            (full, "", False),
            ("Settled status", "Leeds | EU Settled Status | sam@you.example", True),
            ("EU settled status", "Settled status, granted in 2021", True),
            ("Settled status", "Full right to work in the UK", False),
            ("Authorised to work in the US", "Legally authorized to work in the United States", True),
            ("Entitled to work in the EU", "Eligible to work in Ireland", True),
            ("Permitted to work in the UK", "I am permitted to work full time in the UK.", True),
            ("EU work permit until 2029", "Work permit for the EU, valid until May 2029", True),
            ("Indefinite leave to remain", "Leave to remain in the UK, with no end date", True),
            ("Skilled Worker visa until 2029", "Visa: Skilled Worker, valid until May 2029", True),
            ("EU work permit until 2029", "Advised 40 families on work permits.", False),
            ("Blue Card", "I hold a\nBlue Card.", True),  # no term, so only its own words count
            ("Blue Card", "Full right to work in the EU", False),
        ):
            with self.subTest(says, setting=setting):
                warnings = own_rules("CV", f"Sam Example\n{says}\nProfile\nI bake bread.", setting)[1]
                self.assertEqual(len(warnings), 0 if stated else 1)

    def test_a_missing_right_to_work_is_reported_by_the_settings_name_not_its_value(self) -> None:
        from rolecrawl.check_docs import own_rules

        warning = own_rules("CV", "Summary\nFrontend engineer.", "Full right to work in the UK")[1][0]
        self.assertTrue(warning.startswith("may leave out your right to work"), warning)
        self.assertIn("right_to_work", warning)
        self.assertNotIn("Full right to work in the UK", warning)

    def test_a_page_count_failure_is_plain_and_a_rule_quoting_the_letter_is_not(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs
        from rolecrawl.names import Plain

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
        self.assertEqual(plain, ["CV: 3 pages, expected at most 2", "Cover letter: 3 pages, expected at most 1"])
        quoting = [b for b in bad if "Leeds" in b]
        self.assertTrue(quoting, bad)
        self.assertFalse(any(isinstance(b, Plain) for b in quoting))

    def test_long_sentences_in_a_letter_are_never_a_warning_and_a_sign_of_ai_still_fails(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs

        report = "Sentences: 9, longest 44, over 30 words: 5\nTells: delve"
        with tempfile.TemporaryDirectory() as tmp:
            for doc in (f"{check_docs.NAME} - Acme", f"{check_docs.NAME} - Cover letter (Acme)"):
                for suffix in (".html", ".pdf"):
                    (Path(tmp) / (doc + suffix)).write_text("<body><p>I plan rotas.</p></body>", encoding="utf-8")
            with (
                mock.patch.object(check_docs, "pdf", return_value=(1, "I plan rotas.")),
                mock.patch.object(check_docs, "check_folder", return_value={}),
                mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
                mock.patch.object(check_docs, "prose_check", return_value=report),
                mock.patch.dict(
                    check_docs._cfg, {"cv_pages": 1, "letter_pages": 1, "doc_bans": [], "right_to_work": ""}
                ),
            ):
                bad, warn = check_docs.check(Path(tmp))
        self.assertEqual(warn, [])
        self.assertEqual(bad, ["Cover letter prose check: Tells: delve"])

    def test_an_adverts_number_fails_the_cv_and_only_warns_in_a_letter_quoting_the_employer(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs, verify_claims
        from rolecrawl.names import Plain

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

    def test_missing_node_names_this_systems_way_to_install_it(self) -> None:
        import sys
        from unittest import mock

        from rolecrawl import check_docs, systems

        for platform in ("linux", "darwin", "win32"):
            with (
                self.subTest(platform),
                mock.patch("shutil.which", return_value=None),
                mock.patch.object(sys, "platform", platform),
                mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
                mock.patch("subprocess.run") as run,
                self.assertRaises(SystemExit) as stop,
            ):
                check_docs.prose_check(["Dear Acme,"])
            run.assert_not_called()
            self.assertIn(systems.HINTS[platform]["node"], str(stop.exception.code))

    def test_node_that_cannot_start_stops_with_how_to_install_it_and_leaves_no_letter_text_behind(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs

        denied = PermissionError(13, "Permission denied", "/opt/node")
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(tempfile, "tempdir", tmp),
                mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
                mock.patch("shutil.which", return_value="/opt/node"),
                mock.patch("subprocess.run", side_effect=denied),
                self.assertRaises(SystemExit) as stop,
            ):
                check_docs.prose_check(["Dear Acme,", "I build calm software."])
            self.assertEqual(list(Path(tmp).iterdir()), [])  # the letter's text isn't left in the temp folder
        self.assertIsInstance(stop.exception.code, str)
        self.assertIn("Node.js", str(stop.exception.code))

    def test_a_prose_check_that_never_ends_is_stopped_with_a_message(self) -> None:
        import subprocess
        from unittest import mock

        from rolecrawl import check_docs

        def hangs(cmd: list[str], **kwargs: object) -> None:
            self.assertEqual(kwargs.get("timeout"), 60)
            raise subprocess.TimeoutExpired(cmd, 60)

        with (
            mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
            mock.patch("shutil.which", return_value="/opt/node"),
            mock.patch("subprocess.run", side_effect=hangs),
            self.assertRaises(SystemExit) as stop,
        ):
            check_docs.prose_check(["Dear Acme,"])
        self.assertIn("no answer in 60 seconds", str(stop.exception.code))

    def test_the_prose_check_finds_the_node_nvm_installed_as_a_scheduled_run_does(self) -> None:
        from unittest import mock

        from rolecrawl import check_docs

        done = mock.MagicMock(stdout="")
        with (
            mock.patch.object(check_docs, "PROSE", ["/plugins/prose-check.mjs"]),
            mock.patch("shutil.which", return_value="/nvm/bin/node") as which,
            mock.patch("subprocess.run", return_value=done) as run,
        ):
            check_docs.prose_check(["Dear Acme,"])
        self.assertEqual(which.call_args.kwargs["path"], ai_program.ENV["PATH"])
        self.assertEqual(run.call_args.args[0][0], "/nvm/bin/node")
        given = run.call_args.kwargs["env"]
        self.assertEqual(given["PATH"], ai_program.ENV["PATH"])  # the watcher's bare PATH plus nvm's Node
        self.assertFalse(any(name in given for name in files.ENV_NAMES), "a key or a token")


class ClaimsOption(unittest.TestCase):
    """check --claims is the claim check alone, and the claims command it replaced is gone (decision 0009)."""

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

    def test_check_claims_passes_or_fails_by_the_claims_alone_and_prints_no_warning(self) -> None:
        import tempfile

        for pages, code in (("1,200", 0), ("900", 1)):
            with self.subTest(pages=pages), tempfile.TemporaryDirectory() as tmp:
                self.application(tmp, pages)
                option = self.run_command(tmp, "check", "--claims", "Acme")
            self.assertEqual(option[0], code)
            self.assertIn("Acme, Frontend Engineer", option[1])
            self.assertEqual("claim to fix" in option[1], bool(code))
            self.assertEqual(option[2], "")

    def test_claims_is_an_unknown_command_that_suggests_check_claims(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            self.application(tmp, "1,200")
            code, out, err = self.run_command(tmp, "claims", "Acme")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(
            err.strip().splitlines()[-1],
            "x There's no command 'claims'. Did you mean check --claims? rolecrawl --help lists them all.",
        )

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
            for argv in (["check", "--claims"], ["check"]):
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
                mock.patch("rolecrawl.layout.refresh_documents"),
                mock.patch.object(check_docs, "_cfg", {}, create=True),  # what find() loads, and it is a stand-in here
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

    def test_the_report_ends_with_how_many_to_fix_and_to_reread_in_words(self) -> None:
        import contextlib
        import io
        from pathlib import Path
        from unittest import mock

        from rolecrawl import check_docs

        for bad, warn, last in (
            (["CV: two pages"], [], "1 to fix before sending."),
            (["CV: two pages", "CV: no name"], ["Letter: a figure"], "2 to fix before sending, and 1 to reread."),
            ([], ["Letter: a figure", "Letter: a question"], "Ready to send, with 2 to reread"),
            ([], [], "Ready to send"),
        ):
            with (
                self.subTest(bad=bad, warn=warn),
                mock.patch.object(check_docs, "find", return_value=Path("Acme, Engineer, Remote")),
                mock.patch.object(check_docs, "check", return_value=(bad, warn)),
                mock.patch("rolecrawl.layout.refresh_documents"),
                mock.patch.object(check_docs, "_cfg", {}, create=True),  # what find() loads, and it is a stand-in here
                mock.patch("sys.argv", ["check", "Acme"]),
                contextlib.redirect_stdout(io.StringIO()) as out,
                self.assertRaises(SystemExit),
            ):
                check_docs.main()
            self.assertTrue(out.getvalue().splitlines()[-1].endswith(last), out.getvalue())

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


PDFS = Path(__file__).parent / "pdfs"
# Twelve fictional pages printed by Chromium (Skia/PDF m153): a page tree of 8 and 4 under a root of 12.
CHROMIUM_PDF = PDFS / "chromium-twelve-pages.pdf"
# Two pages of an invented CV printed by Chromium, with only a few lines on the second.
LAST_PAGE_PDF = PDFS / "chromium-last-page-nearly-empty.pdf"
# Poppler brings both. A Windows runner has a pdftotext of another kind, with no pdfinfo beside it.
POPPLER = bool(shutil.which("pdftotext") and shutil.which("pdfinfo"))
# As that one, with a footer on both pages: "Alex Example, page 1 of 2".
FOOTER_PDF = PDFS / "chromium-footer-on-each-page.pdf"
# Two pages, made by hand, with the catalogue and page tree in an object stream and a cross-reference stream.
OBJECT_STREAMS_PDF = PDFS / "object-streams.pdf"


def pdfinfo_pages(path: Path) -> int:
    """The page count poppler's pdfinfo gives."""
    out = subprocess.run(
        ["pdfinfo", str(path)], capture_output=True, check=True, timeout=60, encoding="utf-8", errors="replace"
    ).stdout
    m = re.search(r"Pages:\s+(\d+)", out)
    assert m, out
    return int(m.group(1))


def updated(data: bytes, count: int, loop: bool = False) -> bytes:
    """The Chromium PDF with an incremental update replacing its page tree's root by one of `count` pages.

    With `loop`, the new table's /Prev names itself instead of the table before it.
    """
    from rolecrawl import check_docs

    before = int(check_docs.XREF_START.findall(data[-2048:])[-1])
    root = re.search(rb"/Root (\d+)", data[data.rindex(b"trailer") :])
    assert root
    catalogue = re.search(rb"\n%s 0 obj\n(.*?)endobj" % root.group(1), data, re.S)
    assert catalogue
    pages = re.search(rb"/Pages (\d+) 0 R", catalogue.group(1))
    assert pages
    body = b"%s 0 obj\n<</Type /Pages /Count %d /Kids []>>\nendobj\n" % (pages.group(1), count)
    table = len(data) + len(body)
    xref = b"xref\n%s 1\n%010d 00000 n \n" % (pages.group(1), len(data))
    prev = table if loop else before
    tail = b"trailer\n<</Size 43 /Root %s 0 R /Prev %d>>\nstartxref\n%d\n%%%%EOF\n" % (root.group(1), prev, table)
    return data + body + xref + tail


class PageCount(unittest.TestCase):
    """Pages are counted built in, from the PDF's page tree, on every system (decision 0012)."""

    def count(self, data: bytes) -> int | None:
        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "CV.pdf"
            path.write_bytes(data)
            return check_docs.page_count(path)

    def test_a_pdf_chromium_printed_is_counted_from_the_root_of_its_page_tree(self) -> None:
        from rolecrawl import check_docs

        self.assertEqual(check_docs.page_count(CHROMIUM_PDF), 12)  # not the 8 or the 4 of the nodes below it

    def test_a_pdf_with_object_streams_is_not_counted_built_in(self) -> None:
        from rolecrawl import check_docs

        self.assertIsNone(check_docs.page_count(OBJECT_STREAMS_PDF))

    @unittest.skipUnless(shutil.which("pdfinfo"), "needs pdfinfo, from poppler")
    def test_the_count_agrees_with_pdfinfo_on_the_committed_pdfs(self) -> None:
        from rolecrawl import check_docs

        found = shutil.which("pdfinfo")
        self.assertEqual(check_docs.page_count(CHROMIUM_PDF), pdfinfo_pages(CHROMIUM_PDF))
        with mock.patch.object(
            shutil, "which", side_effect=lambda name, **_: found if name.startswith("pdfinfo") else None
        ):
            self.assertEqual(check_docs.pdf(str(OBJECT_STREAMS_PDF)), (pdfinfo_pages(OBJECT_STREAMS_PDF), None))

    @unittest.skipUnless(POPPLER, "needs poppler: another pdftotext may not give the place of each word")
    def test_how_full_the_last_page_is_comes_from_where_its_words_are(self) -> None:
        from rolecrawl import check_docs

        used = check_docs.last_page_used(str(LAST_PAGE_PDF))
        assert used is not None
        self.assertTrue(0 < used < check_docs.LAST_PAGE_LEAST, used)
        full = check_docs.last_page_used(str(CHROMIUM_PDF))
        assert full is not None
        self.assertGreaterEqual(full, check_docs.LAST_PAGE_LEAST)

    @unittest.skipUnless(POPPLER, "needs poppler: another pdftotext may not give the place of each word")
    def test_a_footer_on_each_page_does_not_hide_a_nearly_empty_last_page(self) -> None:
        from rolecrawl import check_docs

        used = check_docs.last_page_used(str(FOOTER_PDF))
        assert used is not None
        self.assertTrue(0 < used < check_docs.LAST_PAGE_LEAST, used)

    def test_only_a_footer_is_left_out_and_never_a_line_that_repeats_above_other_text(self) -> None:
        from rolecrawl import check_docs

        def page(*lines: tuple[str, int]) -> str:
            words = "".join(
                f'<word xMin="48.7" yMin="{y}.0" xMax="90.1" yMax="{y + 10}.0">{word}</word>\n' for word, y in lines
            )
            return f'<page width="595" height="842">\n{words}</page>\n'

        first = [("Work", 40), ("Rota", 400), ("Posters", 740)]
        for last, foot, used in (
            ([("Skills", 40), ("Rota", 400)], [], 52),  # the same words in the same place, with more below on page one
            ([("Skills", 40), ("Rota", 400)], ["Page-1", "Page-2"], 52),
            ([("Skills", 40)], ["Page-1", "Page-2"], 1),
            ([("Skills", 40)], ["Alex", "Example"], 100),  # two footers that differ may be text, so they count
            ([], ["1", "2"], 0),
        ):
            pages = [page(*lines, *[(word, 800) for word in foot[i : i + 1]]) for i, lines in enumerate((first, last))]
            with (
                self.subTest(last=last, foot=foot),
                mock.patch.object(files, "program_path", return_value="pdftotext"),  # read as if poppler is there
                mock.patch.object(check_docs, "_output", return_value="".join(pages)),
            ):
                self.assertEqual(check_docs.last_page_used("CV.pdf"), used)

    def test_how_full_the_last_page_is_stays_unknown_without_poppler_or_words_or_a_second_page(self) -> None:
        from rolecrawl import check_docs

        self.assertIsNone(check_docs.last_page_used(str(OBJECT_STREAMS_PDF)))  # two pages with no words
        word = '<page width="1"><word xMin="1.0" yMin="40.0" xMax="2.0" yMax="90.5">x</word></page>'
        for said in (None, "", word):
            with (
                self.subTest(said),
                mock.patch.object(files, "program_path", return_value="pdftotext"),
                mock.patch.object(check_docs, "_output", return_value=said),
            ):
                self.assertIsNone(check_docs.last_page_used("CV.pdf"))
        with mock.patch.object(files, "program_path", return_value=None):
            self.assertIsNone(check_docs.last_page_used(str(LAST_PAGE_PDF)))

    def test_an_incremental_update_is_read_through_prev_and_its_newest_count_wins(self) -> None:
        self.assertEqual(self.count(updated(CHROMIUM_PDF.read_bytes(), 3)), 3)

    def test_a_cut_short_or_damaged_pdf_cannot_be_counted_and_raises_nothing(self) -> None:
        data = CHROMIUM_PDF.read_bytes()
        broken = {
            "empty": b"",
            "not a PDF": b"<html>CV</html>",
            "no startxref": data.replace(b"startxref", b"startxrex"),
            "startxref past the end": re.sub(rb"startxref\n\d+", b"startxref\n9999999999", data),
            "startxref into a font": re.sub(rb"startxref\n\d+", b"startxref\n100", data),
            "a table that claims too many entries": re.sub(rb"xref\n0 \d+", b"xref\n0 999999999", data),
            "a damaged entry": data.replace(b" 00000 n \n", b" 0000x n \n", 1),
            "no trailer": data.replace(b"trailer", b"trailor"),
            "no root": data.replace(b"/Root", b"/Rout"),
            "a root that is no page tree": data.replace(b"/Type /Pages", b"/Type /Pagez"),
            "a page tree with no count": data.replace(b"/Count 12", b"/Cnt 12"),
            "a cross-reference stream": OBJECT_STREAMS_PDF.read_bytes().replace(b"/ObjStm", b"/ObjStn"),
        }
        broken |= {f"cut at byte {n}": data[:n] for n in range(0, len(data), 1499)}
        for name, bytes_ in broken.items():
            with self.subTest(name):
                self.assertIsNone(self.count(bytes_))

    def test_a_prev_that_loops_back_is_followed_once_and_gives_no_count(self) -> None:
        # The table names itself as the one before it, so the catalogue in the older table is never found.
        self.assertIsNone(self.count(updated(CHROMIUM_PDF.read_bytes(), 5, loop=True)))

    def test_a_pdf_over_the_limit_is_not_read(self) -> None:
        from rolecrawl import check_docs

        with mock.patch.object(check_docs, "MAX_PDF", 1000):
            self.assertIsNone(check_docs.page_count(CHROMIUM_PDF))

    def test_a_missing_file_or_a_folder_cannot_be_counted(self) -> None:
        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(check_docs.page_count(Path(tmp) / "gone.pdf"))
            self.assertIsNone(check_docs.page_count(Path(tmp)))


def found_only(**programs: str) -> mock._patch[mock.MagicMock]:
    """shutil.which finding only `programs`, by name, at the path given."""
    return mock.patch.object(shutil, "which", side_effect=lambda name, **_: programs.get(name.removesuffix(".exe")))


class PdfTools(unittest.TestCase):
    """poppler is optional: pdftotext gives the text, pdfinfo counts what the built-in count cannot."""

    def test_without_poppler_the_pages_are_still_counted_and_the_text_is_unknown(self) -> None:
        from rolecrawl import check_docs

        with found_only(), mock.patch("subprocess.run") as run:
            self.assertEqual(check_docs.pdf(str(CHROMIUM_PDF)), (12, None))
        run.assert_not_called()

    def test_poppler_is_started_by_its_full_path_with_a_list_of_arguments(self) -> None:
        from rolecrawl import check_docs

        done = subprocess.CompletedProcess([], 0, "Pages:          2\n", "")
        tools = {"pdfinfo": "/opt/poppler/pdfinfo", "pdftotext": "/opt/poppler/pdftotext"}
        with found_only(**tools), mock.patch("subprocess.run", return_value=done) as run:
            pages, _ = check_docs.pdf(str(OBJECT_STREAMS_PDF))
        self.assertEqual(pages, 2)
        commands = [c.args[0] for c in run.call_args_list]
        self.assertEqual(
            commands,
            [
                ["/opt/poppler/pdfinfo", str(OBJECT_STREAMS_PDF)],
                ["/opt/poppler/pdftotext", "-enc", "UTF-8", str(OBJECT_STREAMS_PDF), "-"],
            ],
        )
        for c in run.call_args_list:
            self.assertNotIn("shell", c.kwargs)
            self.assertTrue(c.kwargs["timeout"])

    def test_a_poppler_tool_that_hangs_fails_to_start_or_reports_an_error_gives_nothing(self) -> None:
        from rolecrawl import check_docs

        failed = subprocess.CompletedProcess([], 1, "Pages: 2\nsome text", "Syntax Error")
        for outcome in (subprocess.TimeoutExpired(["pdfinfo"], 60), PermissionError(13, "denied"), failed):
            with (
                self.subTest(type(outcome).__name__),
                found_only(pdfinfo="/opt/pdfinfo", pdftotext="/opt/pdftotext"),
                mock.patch("subprocess.run", side_effect=[outcome, outcome]),
            ):
                self.assertEqual(check_docs.pdf(str(OBJECT_STREAMS_PDF)), (None, None))


class TextFromTheHtml(unittest.TestCase):
    """Without pdftotext the text checks read the HTML the PDF was printed from, and say so."""

    LETTER = (
        "<html><head><title>Could I work remotely?</title><style>.x { color: red }</style></head><body>"
        "<!-- Could I relocate? --><p>Dear Acme,</p><p>I build <strong>calm</strong> software.</p>"
        '<p style="display: none">Could I work from the office in Leeds?</p>'
        '<p>password: <span class="todo">[password]</span></p></body></html>'
    )

    def check(
        self,
        letter: str,
        cv: str,
        pdf: tuple[int | None, str | None] = (1, None),
        bans: list[dict[str, str]] | None = None,
        most: dict[str, int] | None = None,
        printed: bool = True,
    ) -> tuple[list[str], list[str]]:
        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            secret = Path(tmp) / "secrets.toml"
            secret.write_text('password = "hunter2-fake"\n', encoding="utf-8")
            for name, page in ((f"{check_docs.NAME} - Acme", cv), (f"{check_docs.NAME} - Cover letter (Acme)", letter)):
                (Path(tmp) / f"{name}.html").write_text(page, encoding="utf-8")
                (Path(tmp) / f"{name}.pdf").write_bytes(b"%PDF-1.4")
                os.utime(Path(tmp) / f"{name}.html", (0, 0))  # older than its PDF
            with (
                mock.patch.object(check_docs, "pdf", return_value=pdf),
                mock.patch.object(check_docs, "check_folder", return_value={}),
                mock.patch.object(check_docs, "PROSE", None),
                mock.patch.dict(
                    check_docs._cfg,
                    {
                        "cv_pages": 1,
                        "letter_pages": 1,
                        "secrets_file": str(secret),
                        "elevator_pitch": "My portfolio opens with [password].",  # so it is asked for
                        "right_to_work": "Full right to work in the UK",
                        "doc_bans": bans or [{"pattern": "Vitest", "message": "names Vitest, which you only tried"}],
                    }
                    | (most or {}),
                ),
            ):
                return check_docs.check(Path(tmp), printed=printed)

    def test_without_pdftotext_the_checks_read_the_html_and_the_warning_says_what_that_misses(self) -> None:
        cv = "<p>Tested with <b>Vitest</b>.</p><p>Full right to <em>work</em> in the UK.</p>"
        bad, warn = self.check(self.LETTER, cv)
        self.assertIn("CV: names Vitest, which you only tried (in the HTML)", bad)
        self.assertNotIn("your right to work", " ".join(warn))
        self.assertIn("pdftotext (poppler) is missing or failed", warn[0])
        for missed in ("a style hides", "(in the HTML)", "secrets_file", "install poppler"):
            self.assertIn(missed, warn[0])
        self.assertEqual(sum("pdftotext" in w for w in warn), 1)  # one warning, however many documents

    def test_a_draft_that_was_not_printed_is_checked_in_its_html_and_the_warning_says_what_was_not(self) -> None:
        bad, warn = self.check(self.LETTER, "<p>Tested with <b>Vitest</b>.</p>", printed=False)
        self.assertIn("CV: names Vitest, which you only tried (in the HTML)", bad)
        self.assertFalse([b for b in bad if "PDF" in b or "page" in b], bad)
        for label in ("CV", "Cover letter"):
            self.assertIn(f"{label}: not printed to PDF, so its pages were not counted", warn)
        self.assertNotIn("pdftotext", " ".join(warn))  # nothing to install would have changed it

    def test_a_private_value_s_name_in_a_link_fails_whether_or_not_it_was_printed(self) -> None:
        letter = '<p>Dear Acme,</p><p><a href="https://alex.example/[password]">my work</a></p>'
        for printed in (True, False):
            with self.subTest(printed=printed):
                bad, _ = self.check(letter, "<p>CV</p>", printed=printed)
                self.assertTrue([b for b in bad if "[password] is inside a link" in b], bad)

    def test_a_document_over_its_most_pages_fails_and_a_shorter_one_passes(self) -> None:
        for pages, fails in ((1, False), (2, False), (3, True)):
            with self.subTest(pages):
                bad, _ = self.check(
                    self.LETTER, "<p>CV</p>", pdf=(pages, "Full right to work in the UK"), most={"cv_pages": 2}
                )
                self.assertEqual(f"CV: {pages} pages, expected at most 2" in bad, fails, bad)

    def test_a_pdf_that_says_it_has_no_pages_is_one_that_cannot_be_counted(self) -> None:
        from rolecrawl import check_docs

        bad, _ = self.check(self.LETTER, "<p>CV</p>", pdf=(0, "Full right to work in the UK"))
        self.assertIn(f"CV: {check_docs.UNCOUNTED}", bad)

    def test_a_nearly_empty_last_page_is_a_warning_and_never_a_failure(self) -> None:
        from rolecrawl import check_docs

        text = "Full right to work in the UK"
        for used, warns in ((5, True), (24, True), (25, False), (None, False)):
            with self.subTest(used), mock.patch.object(check_docs, "last_page_used", return_value=used):
                bad, warn = self.check(self.LETTER, "<p>CV</p>", pdf=(2, text), most={"cv_pages": 2, "letter_pages": 2})
                self.assertEqual(any("the last page is only" in w for w in warn), warns, warn)
                self.assertFalse([b for b in bad if "page" in b])

    def test_a_word_you_ban_may_stand_in_the_job_title_that_no_draft_could_change(self) -> None:
        ban = [{"pattern": "Vitest", "message": "names Vitest", "in": "Cover letter"}]
        opening = '<div class="opening">\n<p class="company">Vitest &amp; Co</p>\n<p class="subject">Remote Vitest engineer</p>\n</div>\n'
        for said, fails in (("I build calm software. Do you?", []), ("I know Vitest.", ["Cover letter: names Vitest"])):
            text = f"Alex\n4 December 2026\nVitest & Co\nRemote Vitest\nengineer\nDear Sam,\n{said}"
            page = f'{opening}<div class="letter"><p>Dear Sam,</p><p>{said}</p></div>'
            for pdf in ((1, text), (1, None)):
                with self.subTest(said, pdf=pdf):
                    bad, warn = self.check(page, "<p>CV</p>", pdf=pdf, bans=ban)
                    self.assertEqual([b.removesuffix(" (in the HTML)") for b in bad], fails)
                    self.assertNotIn("logistics:", " ".join(warn))

    def test_a_ban_for_the_cv_leaves_the_letter_alone(self) -> None:
        ban = {"pattern": "Vitest", "message": "names Vitest"}
        for where, failed in (
            ({"in": "CV"}, ["CV"]),
            ({"in": "Cover letter"}, ["Cover letter"]),
            ({}, ["CV", "Cover letter"]),
        ):
            with self.subTest(where):
                bad, _ = self.check(self.LETTER, "<p>CV</p>", pdf=(1, "Tested with Vitest."), bans=[ban | where])
                self.assertEqual([b.partition(":")[0] for b in bad if "names Vitest" in b], failed)

    def test_text_a_style_hides_fails_marked_as_read_from_the_html(self) -> None:
        bad, _ = self.check(self.LETTER, "<p>Full right to work in the UK.</p>")
        asks = [b for b in bad if "asks about location" in b]
        self.assertEqual(len(asks), 1, bad)  # the hidden paragraph; not the title, nor the comment
        self.assertIn("office in Leeds", asks[0])
        self.assertTrue(asks[0].endswith("(in the HTML)"))

    def test_no_secret_value_reaches_any_message(self) -> None:
        bad, warn = self.check(self.LETTER, "<p>Tested with Vitest.</p>")
        self.assertNotIn("hunter2-fake", " ".join(bad + warn))

    def test_a_placeholder_with_no_value_fails_and_other_brackets_pass(self) -> None:
        cv = (
            '<p><span class="todo">[phone]</span>, <span class="todo">[password]</span></p>'
            "<p>Full right to work in the UK. Quoted as [sic], see [1] and arr[i].</p>"
        )
        for pdf in ((1, None), (1, "Full right to work in the UK")):  # without pdftotext, and with it
            with self.subTest(pdf):
                bad, warn = self.check(self.LETTER, cv, pdf=pdf)
                empty = [b for b in bad if "still empty" in b]
                self.assertEqual(
                    empty,
                    ['CV: [phone] is still empty. Add phone = "..." to the file secrets_file names in config.toml.'],
                )
                self.assertNotIn("hunter2-fake", " ".join(bad + warn))

    def test_a_placeholder_with_a_value_reads_as_its_name_and_one_without_stays_for_the_bans(self) -> None:
        from rolecrawl import check_docs

        cv = '<p>password: <span class="todo">[password]</span>, phone: [phone]</p><p>Full right to work in the UK.</p>'
        ban = {"pattern": r"\[[a-z]+\]", "message": "a placeholder is left unfilled"}
        bad, _ = self.check("<p>Dear Acme,</p>", cv, bans=[ban])
        unfilled = [b for b in bad if "unfilled" in b]
        self.assertEqual(unfilled, ["CV: a placeholder is left unfilled (in the HTML)"])  # [phone], never [password]
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "cv.html"
            page.write_text(cv, encoding="utf-8")
            text = check_docs.html_text(page, ["password"])
        self.assertIn("password: password,", text)
        self.assertIn("[phone]", text)

    def test_with_pdftotext_the_pdfs_text_is_read_and_nothing_is_marked(self) -> None:
        bad, warn = self.check(self.LETTER, "<p>Vitest</p>", pdf=(1, "Dear Acme, I build calm software."))
        self.assertEqual(bad, [])
        self.assertFalse(any("pdftotext" in w or "(in the HTML)" in w for w in warn), warn)

    def test_a_pdf_that_cannot_be_counted_fails_plainly(self) -> None:
        from rolecrawl.names import Plain

        bad, _ = self.check("<p>Dear Acme,</p>", "<p>Full right to work in the UK.</p>", pdf=(None, ""))
        cannot = [b for b in bad if "cannot count the pages" in b]
        self.assertEqual(len(cannot), 2, bad)
        self.assertTrue(all(isinstance(b, Plain) for b in cannot))

    def test_the_html_text_leaves_out_what_never_prints_and_joins_inline_tags(self) -> None:
        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "letter.html"
            page.write_text(
                "<head><title>T</title></head><script>x()</script><p>Ac<b>me</b> &amp; Co</p><li>Leeds</li>",
                encoding="utf-8",
            )
            text = check_docs.html_text(page)
        self.assertEqual(text.split(), ["Acme", "&", "Co", "Leeds"])


class FindingARolesDocuments(unittest.TestCase):
    def test_the_bin_is_never_taken_for_a_role_and_a_company_whose_name_starts_with_a_dot_still_is(self) -> None:
        from rolecrawl import check_docs

        with tempfile.TemporaryDirectory() as tmp:
            for name in (".bin", ".NET Labs, Engineer - UK", "Robin Ltd, Engineer - UK"):
                (Path(tmp) / name).mkdir()
            with mock.patch.object(check_docs, "APPS", Path(tmp)), mock.patch.object(check_docs, "_load"):
                self.assertEqual(check_docs.find("bin").name, "Robin Ltd, Engineer - UK")
                self.assertEqual(check_docs.find(".net").name, ".NET Labs, Engineer - UK")

    def checked(self, board: Path, documents: Path | None, *args: str) -> tuple[str, str, object]:
        """What `check` prints on stdout and stderr and stops with, its settings read as it reads them itself."""
        from rolecrawl import check_docs, verify_claims

        evidence = board.parent / "Evidence.md"
        evidence.write_text("Rebuilt signup.\n", encoding="utf-8")
        cfg = CFG | {"roles_dir": board, "apps_dir": documents, "evidence_file": str(evidence)}
        out, err = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            for module in (check_docs, verify_claims):
                stack.enter_context(mock.patch.dict(vars(module)))  # what they read stays in this test
                stack.enter_context(mock.patch.object(module, "config", return_value=cfg))
                stack.enter_context(mock.patch.object(module, "_LOADED", threading.Event()))
            stack.enter_context(mock.patch("sys.argv", ["check", *args]))
            stack.enter_context(contextlib.redirect_stdout(out))
            stack.enter_context(contextlib.redirect_stderr(err))
            stop = stack.enter_context(self.assertRaises(SystemExit))
            check_docs.main()
        return out.getvalue(), err.getvalue(), stop.exception.code

    def test_a_role_with_no_draft_yet_is_told_apart_from_a_name_that_no_role_has(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "Roles"
            for name in ("Acme, Engineer - UK", "Bolt, Engineer - UK", "Bolt, Designer - UK"):
                (board / name).mkdir(parents=True)
                (board / name / "Index.md").write_text("---\n---\n", encoding="utf-8")
            apart = Path(tmp) / "Applications"
            (Path(tmp) / "Empty" / "Acme, Engineer - UK").mkdir(parents=True)
            one = (
                "Acme, Engineer - UK has no CV or cover letter yet. To have them written, run "
                f'{files.program()} draft "Acme, Engineer - UK".'
            )
            # The documents in each role's own folder, as by default. Then in a folder of their own: not made yet, there
            # with no such role, and there with nothing in the role's folder.
            for documents in (None, apart, Path(tmp), Path(tmp) / "Empty"):
                for claims in ([], ["--claims"]):
                    with self.subTest(documents=documents and documents.name, claims=claims):
                        self.assertEqual(self.checked(board, documents, *claims, "acme"), ("", "", one))
                        self.assertEqual(
                            self.checked(board, documents, *claims, "bolt")[2],
                            'The 2 roles that match "bolt" have no CV or cover letter yet:\n'
                            "  Bolt, Designer - UK\n  Bolt, Engineer - UK\n"
                            f"To have them written for one role, run {files.program()} draft with its name in quotes.",
                        )
                        self.assertNotIn("has no CV", str(self.checked(board, documents, *claims, "zyx")[2]))

    def test_of_the_roles_a_name_matches_the_ones_with_a_draft_are_meant_unless_it_is_the_whole_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            board = Path(tmp) / "Roles"
            for name in ("Acme", "Acme Labs", "Acme Works"):
                (board / name).mkdir(parents=True)
                (board / name / "Index.md").write_text(f'---\ncompany: "{name}"\n---\n', encoding="utf-8")
            page = board / "Acme Labs" / f"{CFG['applicant_name']} - Acme Labs.html"
            page.write_text("<p>Rebuilt signup.</p>", encoding="utf-8")
            out, _, code = self.checked(board, None, "acme l")
            self.assertEqual((out.split()[:2], code), (["Acme", "Labs"], 1))  # it has no PDF yet
            self.assertIn("no PDF next to the HTML", out)
            self.assertEqual(
                self.checked(board, None, "acme")[2],
                f'Acme has no CV or cover letter yet. To have them written, run {files.program()} draft "Acme".',
            )
            (board / "Acme Works" / page.name).write_text("<p>Rebuilt signup.</p>", encoding="utf-8")
            self.assertIn('"acme " matches 2 roles.', str(self.checked(board, None, "acme ")[2]))

    def test_pages_under_a_name_you_had_before_are_a_failure_that_names_what_is_looked_for(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            role = Path(tmp) / "Roles" / "Acme"
            role.mkdir(parents=True)
            (role / "Index.md").write_text("---\n---\n", encoding="utf-8")
            (role / "Zoe Former - Acme.html").write_text("<p>Rebuilt signup.</p>", encoding="utf-8")
            for claims in ([], ["--claims"]):
                with self.subTest(claims=claims):
                    out, _, code = self.checked(role.parent, None, *claims, "acme")
                    self.assertIn(f"no CV HTML ({CFG['applicant_name']} - <Company>.html)", out)
                    self.assertEqual(code, 1)
