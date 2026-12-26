"""Tests for questions.py and asking.py: the six questions, the page to check, and a setup that is stopped."""

from __future__ import annotations

import contextlib
import errno
import io
import json
import tempfile
import unittest
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import asking, choose_ai, cv, files, init, parts, places, questions, saved_files, settings, ui

from .support import TEST_CONFIG, in_the_container, own_home, posix_only

CV = "Marta Ruiz\nStaff Nurse, Hospital La Costa, Valencia, 2019 to now\n" + "Cared for two patients each shift.\n" * 5
CHECK = "Is this right?"
TITLES = "Which job titles do you want?"
COUNTRY = "Which country do you live in?"
WAYS = "Which would you take?"
TOWNS = "Which towns could you get to for work?"
KINDS = "Which kinds of job would you take?"
FIELD = "What's your field?"
DAYS = "At most, how many office days a week for a hybrid role?"


class Session(unittest.TestCase):
    """Setup at a terminal, in folders of its own."""

    # What Enter gives at a question with no default, so that a test answers only what it is about.
    NEEDED: ClassVar[dict[str, str]] = {FIELD: "data engineering"}

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "settings" / "config.toml"
        self.enterContext(
            mock.patch.dict(saved_files.SAVED_IN, {questions.STOPPED_FILE: self.root, "cv.json": self.root})
        )
        self.enterContext(mock.patch("rolecrawl.settings_file.config_path", return_value=self.path))
        self.enterContext(own_home(self.root / "home"))  # the page to check looks at the evidence file
        # Never the name on the account that runs the tests, the country its clock is set to, or its own vaults.
        self.account = self.enterContext(mock.patch.object(questions, "account_name", return_value="Sam Lee"))
        self.here = self.enterContext(mock.patch("rolecrawl.places.here", return_value="Ireland"))
        self.vaults = self.enterContext(mock.patch.object(questions, "vaults", return_value=[]))
        self.ready = self.enterContext(mock.patch.object(choose_ai, "ready", return_value=["claude-code"]))
        self.enterContext(mock.patch.object(choose_ai, "not_ready", return_value=("", "")))
        self.cv = self.root / "cv.txt"
        self.cv.write_text(CV, encoding="utf-8")

    def answer(self, typed: dict[str, list[str]], stop_at: str = "", part: str = "") -> str:
        """What setup said, answered from `typed` and then by Enter. `asked` has each question with its default."""
        self.asked: list[tuple[str, str]] = []
        self.hints: dict[str, str] = {}
        times: Counter[str] = Counter()
        waiting = {q: list(a) for q, a in typed.items()}

        def ask(question: str, default: str = "", _note: str = "", hint: str = "") -> str:
            self.asked.append((question, default))
            self.hints[question] = hint
            times[question] += 1
            if times[question] > 20:
                raise AssertionError(f"asked again and again: {question}")
            if question == stop_at:
                raise KeyboardInterrupt
            return (
                (waiting[question].pop(0) if waiting.get(question) else "") or default or self.NEEDED.get(question, "")
            )

        said = io.StringIO()
        with (
            mock.patch("rolecrawl.ui.ask", side_effect=ask),
            mock.patch("rolecrawl.ui.confirm", side_effect=lambda _question, default=False: default),
            contextlib.redirect_stderr(said),
        ):
            try:
                if part:
                    init.ask_part(part)
                else:
                    self.given = init.your_settings(False)[2]
            except KeyboardInterrupt:
                said.write("stopped")
        return " ".join(said.getvalue().split())

    def set(self) -> dict[str, Any]:
        return files.read_toml(self.path)

    def questions(self) -> list[str]:
        return [q for q, _ in self.asked]


class SixQuestions(Session):
    ANSWERS: ClassVar[dict[str, list[str]]] = {TITLES: ["data engineer"]}

    def test_with_a_cv_enter_answers_all_but_what_nothing_gives_a_reason_for(self) -> None:
        said = self.answer({"Where is your CV?": [str(self.cv)], "What's your field?": ["nursing"]})
        self.assertEqual(
            self.asked,
            [
                ("Where is your CV?", ""),
                (COUNTRY, "Ireland"),
                (WAYS, "1"),
                (KINDS, "1"),
                (TITLES, "Nurse"),
                ("What's your field?", ""),
                ("Where should your matches go?", "1"),
                (CHECK, "yes"),
            ],
        )
        now = self.set()
        self.assertEqual(settings.problems(now), [])
        self.assertEqual((now["applicant_name"], now["first_name"], now["field"]), ("Marta Ruiz", "Marta", "nursing"))
        self.assertEqual((now["country"], now["locale"]), ("Ireland", "en-IE"))
        self.assertEqual((now["search_terms"], now["candidate"]), (["Nurse"], "a Nurse in Ireland"))
        self.assertEqual((now["strengths"], now["salary_floor"], now["max_calls_per_day"]), ([], 0, 400))
        self.assertIn("Your name: Marta Ruiz, from your CV", said)
        self.assertEqual(self.given and self.given.path, self.cv)

    def test_a_question_with_no_reason_for_a_default_has_none_and_enter_is_refused(self) -> None:
        self.account.return_value = self.here.return_value = ""
        typed = {"What's your full name?": ["", "Jo Lee"], COUNTRY: ["", "Spain"], TITLES: ["", "data engineer"]}
        said = self.answer(typed)
        for question in typed:
            self.assertEqual([d for q, d in self.asked if q == question], ["", ""])
        self.assertEqual(said.count("This one needs an answer."), 2)
        self.assertEqual((self.set()["applicant_name"], self.set()["country"]), ("Jo Lee", "Spain"))

    def test_office_work_asks_for_towns_and_the_first_is_where_you_live(self) -> None:
        self.answer(self.ANSWERS | {WAYS: ["1, 2"], TOWNS: ["Cork, Mallow"]})
        now = self.set()
        self.assertEqual((now["work_setup"], now["commutable"]), (["remote", "hybrid"], ["Cork", "Mallow"]))
        self.assertEqual((now["home"], now["office_days_max"]), ("Cork", 2))
        self.assertNotIn(DAYS, self.questions())

    def test_remote_work_alone_asks_for_no_town(self) -> None:
        self.answer(self.ANSWERS)
        self.assertNotIn(TOWNS, self.questions())

    def test_a_country_that_you_added_without_a_locale_or_a_currency_is_no_crash(self) -> None:
        kenya: dict[str, Any] = {"code": "KE", "short": "Kenya", "region": "Europe", "places": ["Nairobi"], "eu": False}
        with mock.patch.dict(places.COUNTRIES, Kenya=kenya):
            with self.assertRaisesRegex(SystemExit, r"no line for currency in \[countries\.Kenya\]"):
                self.answer(self.ANSWERS | {COUNTRY: ["Kenya"]})
            kenya["currency"] = "EUR"
            have = {"country": "Kenya", "job_titles": ["data engineer"], "applicant_name": "Jo Lee"}
            self.assertEqual(questions.worked_out(have)["locale"], "en-GB")

    def test_a_country_that_you_added_needs_no_currency_when_your_settings_name_one(self) -> None:
        kenya: dict[str, Any] = {"code": "KE", "short": "Kenya", "region": "Europe", "places": ["Nairobi"], "eu": False}
        with mock.patch.dict(places.COUNTRIES, Kenya=kenya):
            setup = questions.Setup(have={"country": "Kenya", "currency": "EUR"})
            self.assertEqual(setup.country["places"], ["Nairobi"])
            with mock.patch.object(asking, "ask", side_effect=lambda _label, now, *_a, **_k: now):  # Enter keeps it
                parts.ask_currency(setup)
            self.assertEqual(setup.have["currency"], "EUR")

    def test_part_time_needs_a_kind_of_contract_beside_it(self) -> None:
        said = self.answer(self.ANSWERS | {KINDS: ["4", "1, 4"]})
        self.assertIn("Pick the kind of contract too", said)
        self.assertEqual(self.set()["employment_types"], ["permanent", "part-time"])

    def test_the_field_is_asked_unless_a_title_says_software(self) -> None:
        self.answer({TITLES: ["ios developer"]})
        self.assertNotIn("What's your field?", self.questions())
        self.assertEqual(
            (self.set()["field"], self.set()["candidate"]), ("software engineering", "an ios developer in Ireland")
        )

    def test_your_obsidian_vaults_are_offered_by_number(self) -> None:
        self.vaults.return_value = [self.root / "Main", self.root / "Old"]
        said = self.answer(self.ANSWERS | {"Where should your matches go?": ["9", "2"]})
        self.assertIn("9 is not on the list. Type a number from 1 to 3, or a folder.", said)
        self.assertEqual(Path(self.set()["vault"]).expanduser(), self.root / "Old")

    @posix_only("the container is Linux, and its paths are")
    def test_in_the_container_only_a_folder_of_the_server_is_taken_as_the_vault(self) -> None:
        elsewhere = str(self.root / "Notes")
        where = "Where should your matches go?"
        with in_the_container("/vault"):
            said = self.answer(self.ANSWERS | {where: [elsewhere, "/vault/Work"]})
        self.assertIn("1. Your vault: /vault", said)
        self.assertIn(f"Notes in {elsewhere} would be lost with the container. Your vault is /vault", said)
        self.assertEqual(self.set()["vault"], "/vault/Work")
        self.assertIn("Put it in the profile folder beside compose.yaml, then type its name here.", said)
        self.assertNotIn("drag", said)

    @posix_only("the container is Linux, and its paths are")
    def test_in_the_container_with_no_vault_yet_it_says_how_to_give_it_one(self) -> None:
        where = "Where should your matches go?"
        with in_the_container():
            said = self.answer(self.ANSWERS | {where: ["/vault"]}, stop_at=CHECK)
        self.assertIn("No folder of the server's is at /vault yet. Press Ctrl+C, which keeps your answers.", said)
        self.assertIn(f"as VAULT_DIR in .env, and run {files.IN_IMAGE} init again.", said)

    def test_in_the_container_the_name_of_the_cv_is_enough(self) -> None:
        with (
            in_the_container("/profile", "/vault"),
            mock.patch.object(cv, "place", side_effect=lambda typed: str(self.root / typed)) as place,
        ):
            self.answer(self.ANSWERS | {"Where is your CV?": [self.cv.name]})
        place.assert_called_with(self.cv.name)
        self.assertEqual(self.set()["applicant_name"], "Marta Ruiz")

    def test_a_cv_that_cannot_be_read_is_asked_for_again(self) -> None:
        said = self.answer(
            {"Where is your CV?": [str(self.root / "gone.docx"), str(self.cv)], "What's your field?": ["x"]}
        )
        self.assertEqual([q for q in self.questions() if "CV" in q], ["Where is your CV?"] * 2)
        self.assertIn(str(self.root / "gone.docx"), said)
        self.assertEqual(self.set()["applicant_name"], "Marta Ruiz")

    def test_a_seventh_question_asks_which_ai_unless_claude_code_is_the_only_one_ready(self) -> None:
        for ready, asked in (
            (["claude-code"], False),
            ([], True),
            (["claude-code", "gemini"], True),
            (["gemini"], True),
        ):
            self.ready.return_value = ready
            with self.subTest(ready=ready), mock.patch.object(choose_ai, "get_ready", return_value=True):
                said = self.answer(self.ANSWERS | {"Which AI should do the work?": ["gemini"]})
                self.assertEqual("Which AI should do the work?" in self.questions(), asked)
                self.assertIn(f"{7 if asked else 6} questions, then a page", said)
                self.assertEqual(self.set()["ai_provider"], "gemini" if asked else "claude-code")
            self.path.unlink()


class GoingBack(Session):
    def test_back_returns_to_the_question_before_with_its_answer(self) -> None:
        self.answer({COUNTRY: ["Spain", "Canada"], WAYS: ["back"], TITLES: ["data engineer"]})
        self.assertEqual(
            [a for a in self.asked if a[0] in (COUNTRY, WAYS)],
            [(COUNTRY, "Ireland"), (WAYS, "1"), (COUNTRY, "Spain"), (WAYS, "1")],
        )
        self.assertEqual(self.set()["country"], "Canada")

    def test_back_at_the_country_returns_to_a_name_you_typed(self) -> None:
        self.account.return_value = ""
        name = "What's your full name?"
        self.answer({name: ["Jo Le", "Jo Lee"], COUNTRY: ["back"], TITLES: ["data engineer"]})
        self.assertEqual(
            self.asked[:5],
            [("Where is your CV?", ""), (name, ""), (COUNTRY, "Ireland"), (name, "Jo Le"), (COUNTRY, "Ireland")],
        )
        self.assertEqual(self.set()["applicant_name"], "Jo Lee")

    def test_back_at_a_name_you_typed_returns_to_the_cv(self) -> None:
        self.account.return_value = ""
        name = "What's your full name?"
        self.answer({name: ["Jo Le", "back", "Jo Lee"], COUNTRY: ["back"], TITLES: ["data engineer"]})
        asked = ["Where is your CV?", name, COUNTRY, name, "Where is your CV?", name, COUNTRY]
        self.assertEqual(self.questions()[:7], asked)

    def test_a_job_title_in_square_brackets_is_asked_for_again(self) -> None:
        said = self.answer({TITLES: ["[nurse]", "nurse"]})
        self.assertIn("Leave the square brackets out.", said)
        self.assertEqual(self.set()["job_titles"], ["nurse"])

    def test_back_at_the_first_question_says_that_it_is_the_first(self) -> None:
        said = self.answer({"Where is your CV?": ["back"], TITLES: ["data engineer"]})
        self.assertIn("This is the first question.", said)

    def test_back_on_the_page_to_check_returns_to_the_last_question(self) -> None:
        self.answer(
            {TITLES: ["data engineer"], CHECK: ["back"], "Where should your matches go?": ["", str(self.root / "N")]}
        )
        self.assertEqual(Path(self.set()["vault"]), self.root / "N")

    def test_back_while_a_line_is_changed_leaves_it_as_it_was(self) -> None:
        self.answer(
            {TITLES: ["data engineer"], CHECK: ["4"], WAYS: ["2", "2"], TOWNS: ["Cork", "back", "back"], DAYS: ["back"]}
        )
        self.assertEqual(self.set()["commutable"], ["Cork"])


class PageToCheck(Session):
    def test_a_number_changes_its_line_and_what_follows_from_it(self) -> None:
        said = self.answer({TITLES: ["data engineer"], CHECK: ["12", "3", "yes"], COUNTRY: ["", "United States"]})
        self.assertIn("Type a number from 1 to 9 to change that line", said)
        now = self.set()
        self.assertEqual((now["country"], now["locale"]), ("United States", "en-US"))
        self.assertEqual(now["candidate"], "a data engineer in the United States")

    def test_office_days_are_asked_when_that_line_is_changed(self) -> None:
        self.answer({TITLES: ["data engineer"], WAYS: ["2"], TOWNS: ["Cork"], CHECK: ["4"], DAYS: ["3"]})
        self.assertEqual(self.set()["office_days_max"], 3)

    def test_nothing_is_written_before_the_page_is_accepted(self) -> None:
        self.answer({TITLES: ["data engineer"]}, stop_at=CHECK)
        self.assertFalse(self.path.exists())


class SetUpAlready(Session):
    """A second init shows the page to check, and changes only what you change."""

    def setUp(self) -> None:
        super().setUp()
        self.path.parent.mkdir()
        self.old = files.read_toml(TEST_CONFIG) | {"strengths": ["my own words"], "work_setup": ["remote"]}
        self.old |= {"employment_types": ["permanent"]}
        body = "".join(f"{k} = {files.toml_value(v)}\n" for k, v in self.old.items())
        self.path.write_text(f"# my comment\n{body}", encoding="utf-8")

    def test_enter_changes_nothing_at_all(self) -> None:
        before = self.path.read_bytes()
        said = self.answer({})
        self.assertEqual(self.questions(), [CHECK])
        self.assertIn("Every setting checks out", said)
        self.assertEqual(self.path.read_bytes(), before)

    def test_the_files_of_an_earlier_setup_stand_in_for_a_cv_it_was_never_given(self) -> None:
        evidence, master = self.root / "My evidence.md", self.root / "my-cv.html"
        yours = {"evidence_file": str(evidence), "master_cv": str(master)}
        self.path.write_text(files.set_toml(files.read_text(self.path), yours) or "", encoding="utf-8")
        blank = [files.read_text(files.find(f"templates/{name}")) for name in ("Evidence.md", "master-cv.html")]
        facts, page = "# Evidence\n\nLed 4 people.\n", "<html><body><h1>Alex Example</h1></body></html>"
        for held, said in (
            ((None, None), "none yet 2."),
            ((blank[0], blank[1]), "none yet 2."),
            ((blank[0], "\n"), "none yet 2."),
            ((facts, blank[1]), "none needed, as My evidence.md is filled in 2."),
            ((blank[0], page), "my-cv.html, your master CV. My evidence.md is not filled in yet 2."),
            ((facts, page), "my-cv.html, your master CV 2."),
        ):
            with self.subTest(said):
                for path, text in zip((evidence, master), held, strict=True):
                    if text is not None:
                        path.write_text(text, encoding="utf-8")
                self.assertIn(f"1. Your CV: {said}", self.answer({}))
        with mock.patch.object(files, "read_text", side_effect=self.refused(evidence, master)):
            self.assertIn("1. Your CV: none yet 2.", self.answer({}))

    def test_a_name_that_config_toml_cannot_hold_never_ends_the_page_where_it_is_corrected(self) -> None:
        self.answer({CHECK: ["2", "2"], "What's your full name?": ["[my name]", "Alex Example"]})
        self.assertEqual(self.set()["applicant_name"], "Alex Example")

    def refused(self, *paths: Path) -> Callable[..., str]:
        """files.read_text on a disk that refuses these files."""
        read = files.read_text

        def refuse(path: Path, *args: Any, **kwargs: Any) -> str:
            if path in paths:
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return read(path, *args, **kwargs)

        return refuse

    def test_a_changed_line_leaves_every_other_setting_and_comment(self) -> None:
        self.answer({CHECK: ["6"], TITLES: ["platform engineer"]})
        self.assertIn("# my comment", self.path.read_text(encoding="utf-8"))
        now = self.set()
        changed = {k for k in now if now[k] != self.old.get(k)}
        self.assertLessEqual(changed, {"job_titles", "search_terms", "candidate"})
        self.assertEqual((now["job_titles"], now["strengths"]), (["platform engineer"], ["my own words"]))

    def test_a_pattern_you_wrote_yourself_is_never_read_again_as_an_answer(self) -> None:
        mine = ["re:data[- ]?(engineer|analyst), senior", "research and development engineer"]
        text = self.path.read_text(encoding="utf-8")
        held = files.set_toml(text, {"job_titles": mine})
        self.path.write_text(held or "", encoding="utf-8")
        self.answer({CHECK: ["6"]})
        self.assertEqual(self.set()["job_titles"], mine)

    def test_words_of_your_own_never_follow_a_changed_answer(self) -> None:
        before = {"applicant_name": "Jo Lee", "first_name": "Joey", "country": "Spain", "job_titles": ["nurse"]}
        before |= {"candidate": "a nurse in Spain", "search_terms": ["enfermera"], "locale": "es-ES"}
        after = questions.followed(before, before | {"country": "Ireland", "job_titles": ["midwife"]})
        self.assertEqual((after["candidate"], after["search_terms"]), ("a midwife in Ireland", ["enfermera"]))
        self.assertEqual(after["first_name"], "Joey")


class StoppedSetup(Session):
    def test_it_goes_on_where_it_was(self) -> None:
        said = self.answer({COUNTRY: ["Spain"], WAYS: ["2"]}, stop_at=TOWNS)
        self.assertIn(f"Nothing was changed. Your answers are kept: run {files.program()} init to go on.", said)
        said = self.answer({TOWNS: ["Leeds"], TITLES: ["data engineer"]})
        self.assertIn("Going on from the setup you stopped", said)
        self.assertEqual(self.asked[0], (WAYS, "2"))  # a question that was half answered is asked again, as it stands
        self.assertEqual((self.set()["country"], self.set()["work_setup"]), ("Spain", ["hybrid"]))
        self.assertFalse(saved_files.saved(questions.STOPPED_FILE).exists())

    def test_the_cv_is_read_again_and_asked_for_when_it_has_gone(self) -> None:
        typed = {"Where is your CV?": [str(self.cv)]}
        self.answer(typed, stop_at=COUNTRY)
        self.assertNotIn("Cared for", saved_files.saved(questions.STOPPED_FILE).read_text(encoding="utf-8"))
        self.answer({}, stop_at=TITLES)
        self.assertEqual(self.asked[-1], (TITLES, "Nurse"))
        self.cv.unlink()
        self.answer({}, stop_at=TITLES)
        self.assertEqual(self.asked[0][0], "Where is your CV?")

    def test_one_stopped_before_any_answer_does_not_speak_of_answers(self) -> None:
        said = self.answer({}, stop_at="Where is your CV?")
        self.assertIn("Nothing was changed. stopped", said)
        self.assertNotIn("kept", said)

    @posix_only("Windows has no such rights")
    def test_the_answers_and_the_settings_are_readable_only_by_you(self) -> None:
        self.answer({TITLES: ["data engineer"]}, stop_at=CHECK)
        self.assertEqual(saved_files.saved(questions.STOPPED_FILE).stat().st_mode & 0o777, 0o600)
        self.answer({})
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_a_damaged_or_older_file_of_answers_is_no_reason_to_stop(self) -> None:
        for text in (
            "{half",
            "[]",
            json.dumps({"Which country do you live in?": "Spain"}),
            '{"part": "first", "settings": 3}',
        ):
            saved_files.saved(questions.STOPPED_FILE).write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.answer({TITLES: ["data engineer"]})
                self.assertEqual(self.set()["country"], "Ireland")
                self.path.unlink()

    def test_answers_of_one_part_are_not_taken_up_by_another(self) -> None:
        self.answer({COUNTRY: ["Spain"]}, stop_at=WAYS)
        kept = json.loads(saved_files.saved(questions.STOPPED_FILE).read_text(encoding="utf-8"))
        for part, before, taken in (("", {}, "Spain"), ("jobs", {}, None), ("", {"country": "Peru"}, None)):
            setup = questions.Setup(have={}, before=before, part=part)
            with self.subTest(part=part, before=before), contextlib.redirect_stderr(io.StringIO()):
                setup.go_on()
                self.assertEqual(setup.have.get("country"), taken)
        self.assertEqual(kept["part"], "first")

    def test_answers_that_cannot_be_kept_stop_no_question_and_are_said_to_be_lost(self) -> None:
        with mock.patch.object(saved_files, "save_state", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            said = self.answer({}, stop_at=TITLES)
        self.assertIn("Your answers could not be kept (No space left on device), and nothing was changed", said)

    def test_settings_that_cannot_be_written_keep_the_answers(self) -> None:
        write = files.write_private

        def full(path: Path, text: str) -> None:
            if path == self.path:  # the disk has room for the answers, and none for the settings after them
                raise OSError(errno.ENOSPC, "full")
            write(path, text)

        with mock.patch.object(files, "write_private", side_effect=full), self.assertRaises(OSError):
            self.answer({TITLES: ["data engineer"]})
        self.assertFalse(self.path.exists())
        self.answer({})
        self.assertEqual(self.questions(), [CHECK])
        self.assertEqual(self.set()["job_titles"], ["data engineer"])

    def test_a_folder_that_cannot_be_written_to_stops_setup_before_the_first_question(self) -> None:
        refused = mock.patch("tempfile.TemporaryFile", side_effect=PermissionError(errno.EACCES, "no"))
        with refused, self.assertRaises(PermissionError):
            self.answer({})
        self.assertEqual(self.asked, [])


class NobodyToAsk(unittest.TestCase):
    def test_every_default_makes_settings_that_check_out(self) -> None:
        got = questions.defaults()
        self.assertEqual(settings.problems(got), [])
        self.assertEqual((got["applicant_name"], got["country"]), ("Alex Example", "United Kingdom"))
        self.assertEqual(got["strengths"], got["job_titles"])

    @posix_only("Windows has no such list of accounts")
    def test_only_a_persons_full_name_on_the_account_is_offered(self) -> None:
        for field, uid, offered in (
            ("Jo Lee,,,", 1000, "Jo Lee"),
            ("jo", 1000, ""),
            ("Default User", 1000, ""),
            ("", 1000, ""),
            ("Jo Lee", 0, ""),  # root's account is nobody's
        ):
            entry = mock.Mock(pw_gecos=field)
            with (
                self.subTest(field, uid=uid),
                mock.patch("pwd.getpwuid", return_value=entry),
                mock.patch("os.getuid", return_value=uid),
            ):
                self.assertEqual(questions.account_name(), offered)
        with mock.patch("pwd.getpwuid", side_effect=KeyError):  # a container's user can have no entry
            self.assertEqual(questions.account_name(), "")


class Reachable(unittest.TestCase):
    def test_every_setting_only_you_can_answer_is_asked_for_or_named_as_set_by_hand(self) -> None:
        source = "".join(
            Path(module.__file__ or "").read_text(encoding="utf-8") for module in (questions, parts, choose_ai)
        )
        asked = {k for k in settings.SETTINGS if f'have["{k}"]' in source or f's, "{k}",' in " ".join(source.split())}
        once = (
            "applicant_name country currency salary_floor job_titles field strengths candidate work_setup commutable "
        )
        once += "office_days_max employment_types off_stack_must_haves adjacent_stack outside_field never employment "
        once += "title_exclude claim_rules watchlist vault ai_provider"
        self.assertEqual(set(once.split()) - asked, set())
        self.assertLessEqual(set(questions.BY_HAND), set(settings.SETTINGS))
        page = (files.ROOT / "docs/configuration.md").read_text(encoding="utf-8")
        for name in questions.BY_HAND:
            self.assertIn(f"`{name}`", page)


class VaultList(unittest.TestCase):
    def test_obsidians_own_list_is_read_with_the_open_vault_first(self) -> None:
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("a", "b"):
            (home / name).mkdir()
        listed = {
            "1": {"path": str(home / "a"), "ts": 5},
            "2": {"path": str(home / "b"), "ts": 1, "open": True},
            "3": {"path": str(home / "gone"), "ts": 9},
        }
        folder = home / "config" / "obsidian"
        folder.mkdir(parents=True)
        with (
            mock.patch("sys.platform", "linux"),
            mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": str(home / "config")}),
            mock.patch("pathlib.Path.home", return_value=home),
        ):
            for text, found in ((json.dumps({"vaults": listed}), ["b", "a"]), ("{", []), ('{"vaults": 3}', [])):
                (folder / "obsidian.json").write_text(text, encoding="utf-8")
                with self.subTest(text[:20]):
                    self.assertEqual([p.name for p in questions.vaults()], found)


class OneQuestion(unittest.TestCase):
    """asking.ask, apart from what is asked."""

    def ask(self, *typed: str, default: str = "", **more: Any) -> tuple[Any, str, list[str]]:
        replies, hints = iter(typed), []

        def shown(_question: str, offered: str, _note: str, hint: str) -> str:
            hints.append(hint)
            return next(replies) or offered

        said = io.StringIO()
        with mock.patch.object(ui, "ask", side_effect=shown), contextlib.redirect_stderr(said):
            got = asking.ask("Which?", default, more.pop("read", str), hint="Such as x.", **more)
        return got, " ".join(said.getvalue().split()), hints

    def test_a_refused_answer_is_asked_again_with_the_reason_and_no_hint(self) -> None:
        got, said, hints = self.ask("no", "3", read=int)
        self.assertEqual((got, hints), (3, ["Such as x.", ""]))
        self.assertIn("invalid literal", said)

    def test_yes_takes_the_answer_in_brackets_and_says_which_it_was(self) -> None:
        got, said, _ = self.ask("yes", default="Leeds")
        self.assertEqual((got, said), ("Leeds", "Read as Leeds."))

    def test_back_is_for_the_caller_and_never_an_answer(self) -> None:
        for typed in ("back", "Back", '"back"'):
            with self.subTest(typed), self.assertRaises(asking.BackError):
                self.ask(typed)
