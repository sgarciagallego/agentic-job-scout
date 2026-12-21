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
                    (Path(tmp) / (doc + suffix)).write_text("x")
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
            cv.with_suffix(".html").write_text("<ul><li>Cut page load times by 47%.</li></ul>")
            letter.with_suffix(".html").write_text("<p>Your team of 300 engineers is growing.</p>")
            for doc in (cv, letter):
                doc.with_suffix(".pdf").write_text("x")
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
                path.write_text("")
            found = check_docs.installed_prose_checks(Path(tmp))
        self.assertEqual(len(found), 2)
        self.assertIn("/another/technical-storyteller/1.10.0/", found[-1])  # the newest version is used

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
