"""Tests for add.py: an advert added by hand, with the page, Claude and the pay faked."""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    add,
    calibrate,
    changes,
    collect,
    direct,
    evidence_file,
    files,
    gate,
    job_boards,
    layout,
    listings,
    liveness,
    llm,
    names,
    one_advert,
    pace,
    pay,
    publish,
    research,
    roles,
    run,
    saved_files,
    status,
    web,
)
from rolecrawl.one_advert import Advert, Outcome, Route
from rolecrawl.saved_files import StateBusyError, today

from .support import CFG, Trace, nothing_slow_under_the_lock, one_day, own_state_folder
from .test_tracker import as_obsidian_saves

BOARD_URL = "https://jobs.ashbyhq.com/acme/1111-2222"
PAGE_URL = "https://acme.example/careers/frontend-engineer"
TEXT = "We use React and TypeScript. Fully remote within the UK. Permanent, full-time."
VERDICT = {
    "decision": "include",
    "skills_fit": "High",
    "values": "Medium",
    "values_why": "",
    "company_name": "Acme",
    "remote": "UK",
    "location": "Remote, UK",
    "closes": "",
    "open_to_home": "Yes",
    "location_evidence": "",
    "employment": "Permanent full-time",
    "eligibility_note": "",
    "reason": "Strong React match.",
    "gaps": "",
    "confidence": "High",
    "needs_check": False,
    "hiring_for": "A maker of widgets, hiring a frontend engineer.",
    "why_it_fits": "Your React work is what it asks for.",
    "falls_short": "Nothing it asks for is missing from your evidence.",
    "lacks": [],
    "has_in_part": [],
    "nice_to_have": [],
    "to_check": [],
}
RESEARCH = {
    "what_it_does": "Widgets for all.",
    "size": "Not found",
    "stage": "Not found",
    "hires_from": "UK and Ireland",
    "values": "Care.",
    "red_flags": [],
    "team": "Not found",
    "interview": "Not found",
    "working_there": "Calm.",
    "pay": "Not given",
    "time_off": "30 days",
    "money": "Not given",
    "health_and_family": "Not given",
    "learning": "Not given",
    "employees_say": "Kind.",
    "news": [],
    "not_found": "Its size.",
    "values_fit": "Medium",
    "values_why": "Care.",
    "open_to_home": "Yes",
    "sources": ["https://acme.example/about"],
}
PAY = {
    "pay_min": 60000,
    "pay_max": 70000,
    "pay_basis": "Advertised",
    "pay_advertised": "£60,000 to £70,000",
    "detail": "Stated in the advert.",
}
RESULT_LINE = re.compile(r"^(added|already tracked|would add|failed|skipped)\t[^\t\n]+$")


def board_advert(url: str = BOARD_URL, title: str = "Frontend Engineer", **over: Any) -> Advert:
    """What one_advert.advert gives for a posting on a job board rolecrawl reads."""
    job = listings.job("ashby", "acme", title, "United Kingdom (Remote)", "", url, text=TEXT) | over
    return Advert(Outcome.FOUND, job, Route.BOARD, [], {"ats": "ashby", "slug": "acme"})


def job_in(loc: str, text: str, pay: str = "") -> Any:
    """The entry for one place, as a job board gives it that lists a job once for each."""
    return listings.job("workable", "acme", "Frontend Engineer", loc, "", BOARD_URL, pay, text=text)


def page_advert(url: str = PAGE_URL, **over: Any) -> Advert:
    """What one_advert.advert gives for a page with JobPosting markup, on no job board rolecrawl reads."""
    job = listings.job("careers", "Acme", "Frontend Engineer", "United Kingdom (Remote)", "", url, text=TEXT) | over
    return Advert(Outcome.FOUND, job, Route.CAREERS)


def pasted_advert(url: str = PAGE_URL) -> Advert:
    """What one_advert.advert gives for pasted text: no location, and nothing fetched."""
    return Advert(
        Outcome.FOUND, listings.job("pasted", "Acme", "Frontend Engineer", "", "", url, text=TEXT), Route.PASTED
    )


REAL_ADVERT = one_advert.advert  # kept before the tests stand in for it


class Added(unittest.TestCase):
    """A temporary vault, state folder and verdicts folder, with the page, Claude and the pay faked."""

    def setUp(self) -> None:
        self.state = own_state_folder(self)
        self.enterContext(one_day())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "Evidence.md").write_text("# Evidence\n\nBuilt React apps at Acme.\n", encoding="utf-8")
        self.reviews = self.root / "reviews"
        self.cfg = CFG | {
            "roles_dir": self.root / "Tracker" / "Roles",
            "tracker_dir": self.root / "Tracker",
            "runs_dir": self.root / "Tracker" / "Runs",
            "apps_dir": None,
            "evidence_file": str(self.root / "Evidence.md"),
            "tracker_min_fit": "Medium",
        }
        self.verdict = dict(VERDICT)
        self.research = dict(RESEARCH)
        self.reviewed: list[str] = []
        self.adverts: dict[str, Advert] = {}
        for patch in (
            mock.patch.object(add, "REVIEWS", self.reviews),
            mock.patch.object(run, "REVIEWS", self.reviews),
            mock.patch.object(add, "review", side_effect=self.review),
            mock.patch.object(add, "pay", return_value=PAY),
            mock.patch.object(research, "light", side_effect=lambda *_a, **_k: dict(self.research)),
            mock.patch.object(one_advert, "advert", side_effect=self.read),
            mock.patch.object(job_boards, "COMPANIES", self.root / "shipped-companies.json"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def read(self, url: str, text: str = "", company: str = "") -> Advert:
        del text, company
        found = self.adverts.get(url) or board_advert(url)
        return Advert(found.outcome, dict(found.job) if found.job else None, found.route, found.others, found.board)

    def review(self, jobs: list[dict[str, Any]], _cfg: Any) -> list[dict[str, Any]]:
        for j in jobs:
            self.reviewed.append(j["url"])
            j["verdict"] = dict(self.verdict)
        return jobs

    def add_advert(self, url: str = BOARD_URL, **kwargs: Any) -> add.Result:
        return add.add_advert(self.cfg, url, **kwargs)

    def index_text(self, r: add.Result) -> str:
        assert r.index is not None
        return r.index.read_text(encoding="utf-8")

    def your_rules(self, r: add.Result) -> str:
        """What the role's Index says that your rules make of it."""
        glance = roles.sections(self.index_text(r))[1][layout.GLANCE]
        return layout.read_rows(glance, ["Your rules"])[0]["Your rules"]

    def in_full(self, r: add.Result) -> str:
        """The full reasons, which are in the fold below that table."""
        glance = roles.sections(self.index_text(r))[1][layout.GLANCE]
        return roles.unfolded(glance, layout.MORE_TITLE)

    def to_check(self, r: add.Result) -> str:
        return roles.sections(self.index_text(r))[1][layout.CHECK]

    def seen(self) -> list[str]:
        return list(saved_files.load_state("seen.json", []))

    def command(self, *argv: str, stdin: str = "") -> tuple[int, str, str]:
        """Run `add` as the command line would: its exit code, stdout and stderr."""
        out, err = io.StringIO(), io.StringIO()
        handler = logging.StreamHandler(err)
        logger = logging.getLogger("rolecrawl")

        def logging_to_err() -> None:
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)

        code = 0
        with (
            mock.patch("sys.argv", ["rolecrawl add", *argv]),
            mock.patch("sys.stdin", io.StringIO(stdin)),
            mock.patch.object(add, "setup_logging", logging_to_err),
            mock.patch.object(add, "config", return_value=self.cfg),
            mock.patch.object(logger, "propagate", False),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            try:
                add.main()
            except SystemExit as e:
                code = 1 if isinstance(e.code, str) else int(e.code or 0)
                if isinstance(e.code, str):
                    err.write(e.code + "\n")  # as cli.py shows it
            finally:
                logger.removeHandler(handler)
        return code, out.getvalue(), err.getvalue()


class PaidFor(Added):
    def test_the_caller_is_told_once_the_review_is_paid_for_and_before_the_next_step(self) -> None:
        told: list[int] = []
        with mock.patch.object(add, "pay", side_effect=RuntimeError("stopped")), self.assertRaises(RuntimeError):
            self.add_advert(reviewed=lambda: told.append(len(self.reviewed)))
        self.assertEqual(told, [1])
        stopped = llm.UnavailableError("Claude is signed out")
        with mock.patch.object(add, "review", side_effect=stopped), self.assertRaises(llm.UnavailableError):
            self.add_advert(reviewed=lambda: told.append(0))
        self.assertEqual(told, [1])


class ADamagedFile(Added):
    """A saved file that is damaged stops an add before the AI is paid, as each of them is written after that."""

    def test_nothing_is_paid_for_when_a_file_that_is_saved_after_the_review_is_damaged(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        for name in ("companies.json", "seen.json", "fingerprints.json"):
            path = saved_files.saved(name)
            files.write_text(path, '["half')
            with self.subTest(name), self.assertRaisesRegex(saved_files.DamagedError, name):
                self.add_advert()
            path.unlink()
        self.assertEqual(self.reviewed, [])
        self.assertEqual(self.add_advert().outcome, add.ADDED)

    def test_one_that_the_advert_does_not_need_stops_nothing(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        self.adverts = {PAGE_URL: pasted_advert()}  # on no job board, and without a fingerprint
        for name in ("companies.json", "fingerprints.json"):
            files.write_text(saved_files.saved(name), '["half')
        self.assertEqual(self.add_advert(PAGE_URL).outcome, add.ADDED)

    def test_one_that_only_the_estimate_of_the_pay_reads_stops_nothing_either(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        for name in ("robots.json", "market_pay.json"):
            files.write_text(saved_files.saved(name), '["half')
        self.adverts = {PAGE_URL: pasted_advert()}  # which names no pay
        with (
            mock.patch.object(add, "pay", pay.pay),
            mock.patch.dict(web._robots, clear=True),
            mock.patch.object(web, "_fetch_robots", return_value=("", 503)) as asked,
            self.assertLogs("rolecrawl.saved_files", "WARNING"),
        ):
            self.assertEqual(self.add_advert(PAGE_URL).outcome, add.ADDED)
        asked.assert_called()


class ASiteThatRests(Added):
    """An advert on a site that is left alone says until when, and how to add it now (decision 0077)."""

    def test_the_time_is_said_whichever_page_was_read_in_place_of_the_job_board(self) -> None:
        def turned_away(*_: Any) -> Advert:
            pace.note_refused_by("api.example")
            return Advert(outcome)

        now = datetime(2026, 12, 26, 14)
        for outcome, rest, when in (
            (
                Outcome.NO_ANSWER,
                4 * 3600 + 45 * 60 - 20,
                "18:45 on 26 December",
            ),  # up to the whole minute, and never before the time
            (Outcome.NO_POSTING, 86400, "14:00 on 27 December"),
        ):
            with (
                self.subTest(outcome),
                mock.patch("time.time", now.timestamp),
                mock.patch.object(one_advert, "advert", side_effect=turned_away),
                mock.patch.object(pace, "rests_until", lambda hosts, r=rest: now.timestamp() + r if hosts else 0.0),
                self.assertLogs("rolecrawl.add", "ERROR") as said,
            ):
                pace.note_refused_by("other.example")  # by an advert before this one
                r = self.add_advert()
                add.tell(BOARD_URL, r)
                self.assertEqual((r.outcome, r.read), (add.FAILED, outcome))
                self.assertIn(
                    f"{BOARD_URL}: This site asked rolecrawl to wait until {when}. To go ahead now, give the advert's "
                    "text with --text FILE, or run this again then.",
                    said.output[0],
                )
                self.assertEqual(
                    names.short(r.problem),
                    f"its site asked rolecrawl to wait until {when}. "
                    "Paste the advert's text, or wait until then. Then move the card back into To add.",
                )

    def test_a_page_that_gave_no_answer_on_a_site_that_never_refused_says_so_as_before(self) -> None:
        self.adverts[BOARD_URL] = Advert(Outcome.NO_ANSWER)
        pace.note_refused_by("busy.example")  # by an advert before this one
        with mock.patch.object(pace, "rests_until", lambda hosts: 1.8e9 if hosts else 0.0):
            self.assertEqual(self.add_advert().problem, add.READ_PROBLEMS[Outcome.NO_ANSWER])


class TheStages(Added):
    """`add.add_advert` runs its stages in order, and none of the steps that belong to a run."""

    NEVER = (
        (publish, "write_run_note"),
        (run, "report_run"),
        (status, "write_status"),
        (publish, "notify"),
        (calibrate, "report"),
        (research, "closed_to_home"),
        (collect, "collect"),
        (direct, "resolve"),
        (liveness, "check"),
        (changes, "mark_tracked"),
        (run, "source_health"),
        (run, "prune"),
        (run, "sort_verdicts"),
        (run, "discover"),
    )

    def test_the_stages_run_in_order_and_no_run_only_step_is_called(self) -> None:
        trace = Trace()
        steps = [
            (run, "stop_for_flat_notes"),
            (evidence_file, "stop_for_unfilled_evidence"),
            (one_advert, "advert"),
            (publish, "tracked_as"),
            (gate, "broken"),
            (add, "review"),
            (add, "pay"),
            (research, "research_jobs"),
            (publish, "publish"),
            (add, "update_state"),
            (changes, "remember"),
            (run, "save_verdicts"),
            (direct, "add_boards"),
        ]
        with contextlib.ExitStack() as stack:
            for target, name in steps:
                real = getattr(target, name)
                stack.enter_context(mock.patch.object(target, name, trace.fake(name, effect=real)))
            for target, name in self.NEVER:
                stack.enter_context(mock.patch.object(target, name, side_effect=AssertionError(f"{name} was called")))
            r = self.add_advert()
        self.assertEqual(r.outcome, add.ADDED)
        self.assertEqual([e.removeprefix("call ") for e in trace.events], [name for _, name in steps])

    def test_nothing_slow_runs_while_the_state_lock_is_held(self) -> None:
        held: list[tuple[str, bool]] = []
        for target, name in ((add, "review"), (add, "pay"), (one_advert, "advert"), (research, "light")):
            real = getattr(target, name)

            def spy(*args: Any, _name: str = name, _real: Any = real, **kwargs: Any) -> Any:
                held.append((_name, saved_files.holding_lock()))
                return _real(*args, **kwargs)

            patch = mock.patch.object(target, name, side_effect=spy)
            patch.start()
            self.addCleanup(patch.stop)
        with nothing_slow_under_the_lock() as tried:
            self.assertEqual(self.add_advert().outcome, add.ADDED)
        self.assertEqual(tried, [])
        self.assertEqual(sorted(held), [("advert", False), ("light", False), ("pay", False), ("review", False)])

    def test_a_role_research_finds_closed_keeps_why_it_fits_and_says_what_a_run_would_do(self) -> None:
        self.research["open_to_home"] = "No"
        self.research["hires_from"] = "the US only ([careers](https://acme.example/careers))"
        r = self.add_advert()
        self.assertEqual(r.outcome, add.ADDED)
        self.assertIn("Your React work is what it asks for.", roles.sections(self.index_text(r))[1][layout.FITS])
        self.assertEqual(
            self.your_rules(r), "A run would have left it out, because it is closed to people where you live"
        )
        self.assertIn('research found it closed to someone living in United Kingdom: "the US only"', self.in_full(r))
        self.assertEqual(r.would_drop, [add.CLOSED])

    def test_max_research_per_run_never_stops_an_add_from_being_researched(self) -> None:
        self.cfg["max_research_per_run"] = 0
        r = self.add_advert()
        self.assertIn("Widgets for all", (r.index.parent / "Company.md").read_text(encoding="utf-8"))  # type: ignore[union-attr]

    def test_a_failed_review_writes_nothing_and_remembers_nothing(self) -> None:
        self.verdict = {"decision": "error", "reason": "review failed: boom"}
        r = self.add_advert()
        self.assertEqual((r.outcome, r.problem), (add.FAILED, add.REVIEW_FAILED))
        self.assertFalse(self.cfg["roles_dir"].exists())
        self.assertEqual(self.seen(), [])


class AlwaysPublished(Added):
    """Whatever a run would have made of it, the role is written, and its Index says why a run would have left it out."""

    def test_an_excluded_advert_is_published_with_claudes_reason_quoted_first(self) -> None:
        self.verdict |= {"decision": "exclude", "reason": "Needs Go."}
        r = self.add_advert()
        self.assertEqual(r.outcome, add.ADDED)
        self.assertEqual(self.your_rules(r), "A run would have left it out, because the review excluded it")
        self.assertIn('A run would have left it out: the AI\'s review excluded it: "Needs Go."', self.in_full(r))
        self.assertIn('status: "Shortlisted"', self.index_text(r))
        self.assertIn('source: "by hand"', self.index_text(r))
        self.assertIn('source: "ashby"', (r.index.parent / "Ad.md").read_text(encoding="utf-8"))  # type: ignore[union-attr]

    def test_claudes_words_are_quoted_with_their_markdown_escaped(self) -> None:
        self.verdict |= {"decision": "exclude", "reason": "**Pay:** see [here](https://x.example) \u201cnow\u201d"}
        said = self.in_full(self.add_advert())
        self.assertIn("excluded it: \"\\*\\*Pay:\\*\\* see \\[here\\]\\(x.example\\) 'now'\"", said)

    def test_a_run_verdict_from_the_same_day_is_kept_beside_the_hand_added_one(self) -> None:
        crawled = board_advert().job
        assert crawled is not None
        self.reviews.mkdir()
        run.save_verdicts([crawled | {"verdict": {"decision": "exclude", "gaps": "Go"}}])
        self.add_advert()
        saved = json.loads((self.reviews / f"{today()}_reviewed.json").read_text(encoding="utf-8"))
        self.assertEqual([bool(j.get("by_hand")) for j in saved], [False, True])

    def test_a_broken_rule_is_named_with_its_setting(self) -> None:
        self.adverts[BOARD_URL] = board_advert(title="Office Manager")
        r = self.add_advert()
        self.assertEqual((r.outcome, r.would_drop), (add.ADDED, ["title"]))
        self.assertEqual(self.your_rules(r), "A run would have left it out, for its title")
        self.assertIn("its title has none of your `job_titles`", self.in_full(r))

    def test_every_rule_it_breaks_is_named_with_the_entry_that_matched(self) -> None:
        self.adverts[BOARD_URL] = board_advert(title="Junior Frontend Engineer", employment="Contract")
        r = self.add_advert()
        self.assertEqual(r.would_drop, ["title"])  # what calibration counts: the rule a run would count it under
        self.assertEqual(self.your_rules(r), "A run would have left it out, for its title and its kind of contract")
        point = self.in_full(r)
        self.assertIn('`core_title_exclude` and `title_exclude` have "junior"', point)
        self.assertIn("it is contract work, which your `employment_types` leave out", point)

    def test_the_command_says_why_a_run_would_have_left_out_a_role_it_added(self) -> None:
        self.adverts[BOARD_URL] = board_advert(title="Junior Frontend Engineer")
        self.verdict["decision"] = "exclude"
        _, _, err = self.command(BOARD_URL)
        self.assertIn('have "junior"; excluded by the review. Its Index note says so too.', err)

    def test_a_fit_below_tracker_min_fit_is_named_with_the_threshold(self) -> None:
        self.verdict["skills_fit"] = "Low"
        r = self.add_advert()
        self.assertEqual(self.your_rules(r), "A run would have left it out, for its skills fit")
        self.assertIn("its skills fit, Low, is under `tracker_min_fit` (Medium)", self.in_full(r))
        self.assertEqual(r.would_drop, [add.BELOW_FIT])

    def test_an_advert_a_run_would_add_says_so(self) -> None:
        r = self.add_advert()
        self.assertEqual((self.your_rules(r), self.in_full(r)), ("Passes", ""))
        self.assertEqual(r.would_drop, [])

    def test_pasted_text_with_no_location_says_the_location_rules_were_not_checked(self) -> None:
        self.adverts[PAGE_URL] = pasted_advert()
        self.verdict |= {"remote": "Unclear", "location": ""}
        r = self.add_advert(PAGE_URL, text=TEXT)
        self.assertIn("Its place was not checked, as the advert gives none", self.your_rules(r))
        self.assertIn("`watchlist`", self.to_check(r))
        self.assertNotIn("fingerprints.json", [p.name for p in self.state.iterdir()])  # pasted words are no fingerprint

    def test_draft_writes_the_index_at_to_draft_in_its_one_write(self) -> None:
        r = self.add_advert(draft=True)
        self.assertIn('status: "To draft"', self.index_text(r))

    def test_the_verdict_is_saved_with_by_hand_and_what_a_run_would_have_dropped(self) -> None:
        self.verdict["decision"] = "exclude"
        self.add_advert()
        saved = json.loads((self.reviews / f"{today()}_reviewed.json").read_text(encoding="utf-8"))
        self.assertEqual([(j["by_hand"], j["would_drop"]) for j in saved], [(True, [add.EXCLUDED])])

    def test_the_days_run_note_is_left_as_it_is(self) -> None:
        note = self.cfg["runs_dir"] / f"{today()}.md"
        note.parent.mkdir(parents=True)
        note.write_text("# Job search run\n", encoding="utf-8")
        self.add_advert()
        self.assertEqual([p.name for p in self.cfg["runs_dir"].iterdir()], [note.name])
        self.assertEqual(note.read_text(encoding="utf-8"), "# Job search run\n")


class VaultAway(Added):
    """With the vault away an add costs nothing, and one that ends as the vault goes is never lost in a new folder."""

    def setUp(self) -> None:
        super().setUp()
        self.vault = self.root / "Notes"
        self.cfg |= {
            "vault": str(self.vault),
            "tracker_dir": self.vault / "Job search",
            "roles_dir": self.vault / "Job search" / "Roles",
        }
        saved_files.save_state("seen.json", ["https://example.com/old"])

    def test_nothing_is_read_asked_or_made(self) -> None:
        for options in ((), ("--dry-run",)):
            code, out, err = self.command(*options, BOARD_URL)
            self.assertEqual((code, out), (1, ""))
            self.assertIn(f"Your vault is not at {self.vault}, so nothing was done.", err)
        self.assertEqual(self.reviewed, [])
        self.assertFalse(self.vault.exists())

    def test_a_vault_that_goes_while_the_advert_is_read_stops_the_command_before_anything_is_paid_for(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        found = one_advert.advert(BOARD_URL)

        def read(*_: Any) -> Advert:
            shutil.rmtree(self.vault)
            return found

        with mock.patch.object(one_advert, "advert", side_effect=read):
            code, _, err = self.command(BOARD_URL)
        self.assertEqual(code, 1)
        self.assertIn(f"so nothing was added for {BOARD_URL}", err)
        self.assertEqual(self.reviewed, [])
        self.assertFalse(self.vault.exists())

    def test_a_vault_that_goes_while_the_advert_is_reviewed_stops_the_command_and_remembers_nothing(self) -> None:
        self.cfg["roles_dir"].mkdir(parents=True)
        with mock.patch.object(research, "light", side_effect=lambda *_a, **_k: shutil.rmtree(self.vault)):
            code, _, err = self.command(BOARD_URL, BOARD_URL + "2")
        self.assertEqual(code, 1)
        self.assertIn(f"so nothing was added for {BOARD_URL} or any link after it.", err)
        self.assertFalse(self.vault.exists())
        self.assertEqual(saved_files.load_state("seen.json", []), ["https://example.com/old"])


class OnceAPlace(Added):
    """A job its board lists once for each place is judged as a run judges it: one entry that passes is enough."""

    PARIS = ("Paris, France (Remote)", "")

    def listed(self, *entries: tuple[str, str], text: str = "We use React.", route: Route = Route.BOARD) -> add.Result:
        """The result for an advert with one entry for each place and pay, held against what a run keeps of them."""
        listed = [job_in(loc, text, pay) for loc, pay in entries]
        other = listings.job("workable", "acme", "Web Developer", "UK (Remote)", "", BOARD_URL + "9", text=text)
        job = one_advert.pick(BOARD_URL, [*listed, other])
        self.adverts[BOARD_URL] = Advert(Outcome.FOUND, job, route, [*listed, other])
        kept, dropped = gate.gate([dict(j) for j in listed], self.cfg, set(), set())
        r = self.add_advert()
        self.assertEqual(r.would_drop == [], bool(kept))
        self.assertTrue(set(r.would_drop) <= set(dropped))
        saved = json.loads((self.reviews / f"{today()}_reviewed.json").read_text(encoding="utf-8"))
        self.assertEqual(saved[0]["loc"], "; ".join(loc for loc, _ in entries if loc))  # the note has every place
        if kept:
            self.assertEqual(saved[0]["where_doubt"], kept[0]["where_doubt"])
        return r

    def test_one_that_passes_beside_a_place_abroad_is_not_said_to_be_left_out(self) -> None:
        self.assertEqual(self.listed(self.PARIS, ("(Remote)", "")).would_drop, [])

    def test_a_doubt_about_the_place_that_passes_is_kept_unless_another_passes_without_one(self) -> None:
        for n, places in enumerate((("Nonesuch (Remote)",), ("Nonesuch (Remote)", "United Kingdom (Remote)"))):
            with self.subTest(places):
                self.cfg["roles_dir"] = self.root / str(n)
                self.cfg["roles_dir"].mkdir()
                self.reviews.mkdir(exist_ok=True)
                (self.reviews / f"{today()}_reviewed.json").unlink(missing_ok=True)
                self.assertEqual(self.listed(self.PARIS, *((place, "") for place in places)).would_drop, [])

    def test_entries_that_each_break_a_rule_break_one_together_and_the_first_gives_the_reason(self) -> None:
        r = self.listed(self.PARIS, ("London, United Kingdom", ""))
        self.assertEqual(r.would_drop, ["remote elsewhere"])
        self.assertIn(r'its location is "Paris, France \(Remote\)"', self.in_full(r))

    def test_a_rule_broken_by_an_entry_whose_place_passes_is_named_before_a_place_that_does_not(self) -> None:
        text = "3 days a week in the office. You know Go, Rails and PHP. We pay into a 401(k)."
        hybrid = {"work_setup": ["remote", "hybrid"], "commutable": ["Paris"], "office_days_max": 1}
        for loc, over, breaks in (
            ("Paris, France (Remote)", {}, "remote elsewhere"),
            ("Paris, France", hybrid, "too many office days"),
        ):
            with self.subTest(breaks):
                self.cfg |= over | {"roles_dir": self.root / breaks, "off_stack_must_haves": ["Go", "Rails", "PHP"]}
                self.cfg["roles_dir"].mkdir()
                (self.reviews / f"{today()}_reviewed.json").unlink(missing_ok=True)
                self.assertEqual(gate.drop_reason(job_in(loc, text), gate.Rules(self.cfg)), breaks)
                r = self.listed((loc, ""), ("United Kingdom (Remote)", ""), text=text)
                self.assertEqual(r.would_drop, ["off-stack must-haves"])
                saved = json.loads((self.reviews / f"{today()}_reviewed.json").read_text(encoding="utf-8"))
                self.assertEqual(saved[0]["where_doubt"], "")  # not the one about Paris

    def test_higher_pay_for_another_country_never_clears_your_salary_floor(self) -> None:
        r = self.listed(("United Kingdom (Remote)", "30000-40000 GBP"), (self.PARIS[0], "90000-100000 GBP"))
        self.assertEqual(r.would_drop, ["pay under floor"])


class Duplicates(Added):
    """An advert the tracker has already writes nothing; one a run only reviewed is added again."""

    def tracked_role(self, folder: str = "Roles", advert: str = BOARD_URL, company: str = "Acme") -> Path:
        index: Path = self.cfg["tracker_dir"] / folder / "Acme, Frontend Engineer" / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(
            f'---\ncompany: "{company}"\nrole: "Frontend Engineer"\nadvert: "{advert}"\n---\n', encoding="utf-8"
        )
        return index

    def files_now(self) -> list[Path]:
        return sorted(p for p in self.root.rglob("*") if p.is_file())

    def test_an_advert_tracked_by_its_address_writes_nothing_and_says_where(self) -> None:
        index = self.tracked_role()
        before = self.files_now()
        r = self.add_advert()
        self.assertEqual((r.outcome, r.index, r.archived), (add.TRACKED, index, False))
        self.assertEqual(self.files_now(), before)
        self.assertEqual(self.reviewed, [])

    def test_an_advert_tracked_by_the_address_you_gave_counts_as_tracked(self) -> None:
        self.tracked_role(advert="https://acme.example/jobs/1", company="Other")
        self.adverts["https://acme.example/jobs/1"] = board_advert()  # the board's own address differs
        self.assertEqual(self.add_advert("https://acme.example/jobs/1").outcome, add.TRACKED)

    def test_an_advert_tracked_by_company_and_title_counts_as_tracked(self) -> None:
        self.tracked_role(advert="https://elsewhere.example/9")
        self.assertEqual(self.add_advert().outcome, add.TRACKED)

    def test_an_archived_role_is_tracked_and_the_command_names_restore(self) -> None:
        self.tracked_role(folder="Archive")
        code, out, err = self.command(BOARD_URL)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("already tracked\t"))
        self.assertIn('restore "Acme, Frontend Engineer"', err)

    def test_a_role_added_by_hand_is_dropped_when_a_run_crawls_it(self) -> None:
        self.add_advert()
        crawled = board_advert().job
        assert crawled is not None
        passed, dropped = gate.gate([crawled], self.cfg, set(), publish.known_roles(self.cfg))
        self.assertEqual((passed, dropped), ([], {"already seen": 1}))

    def test_an_advert_a_run_reviewed_and_left_out_is_added_again(self) -> None:
        saved_files.update_state("seen.json", lambda _: [BOARD_URL], [])
        self.cfg["roles_dir"].mkdir(parents=True)
        r = self.add_advert()
        self.assertEqual(r.outcome, add.ADDED)
        self.assertEqual(self.reviewed, [BOARD_URL])

    def test_a_pasted_advert_that_names_no_employer_is_refused_with_what_to_do_and_added_once_you_name_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "advert.txt"
            text.write_text(f"Frontend Engineer\n{TEXT}", encoding="utf-8")
            first, second = "https://jobs.example/1", "https://jobs.example/2"
            self.verdict["company_name"] = ""
            with mock.patch.object(one_advert, "advert", REAL_ADVERT):
                self.assertTrue(self.command("--text", str(text), first)[1].startswith("added\t"))
                code, out, err = self.command("--text", str(text), second)
                self.assertEqual((code, out.split("\t")[0], len(self.reviewed)), (0, "already tracked", 1))
                self.assertIn("jobs.example, Frontend Engineer", err)
                self.assertIn("give that employer's name (--company, or the card's title)", " ".join(err.split()))
                same = self.command("--text", str(text), first)[2]  # its own link: nothing to doubt
                self.assertNotIn("another employer", same)
                self.assertTrue(self.command("--text", str(text), "--company", "Bolt", second)[1].startswith("added\t"))
                Path(self.cfg["roles_dir"] / "jobs.example, Frontend Engineer - UK").rename(
                    self.cfg["roles_dir"] / "A role read before Bolt's"
                )
                again = add.add_advert(self.cfg, second, text.read_text(encoding="utf-8"))
                assert again.index is not None
                self.assertEqual((again.outcome, again.problem), (add.TRACKED, ""))
                self.assertIn("Bolt", again.index.parent.name)  # by its own link, not the first role with its title

    def test_other_text_at_a_link_the_tracker_has_is_another_advert_and_is_refused(self) -> None:
        other = "Product Designer\n\nYou draw our screens."
        for link, again, title in (
            (PAGE_URL, PAGE_URL, "Frontend Engineer"),
            (BOARD_URL, f"{BOARD_URL}?utm=x", "Backend Engineer"),  # a link on a job board is normalised
        ):
            with self.subTest(link), mock.patch.object(one_advert, "advert", REAL_ADVERT):
                first = self.add_advert(link, text=f"{title}\n\n{TEXT}", company="Acme")
                self.assertEqual(first.outcome, add.ADDED)
                before = self.files_now()
                r = self.add_advert(again, text=other, company="Acme")
                self.assertEqual((r.outcome, r.index, r.problem), (add.TRACKED, first.index, add.SAME_LINK))
                same = self.add_advert(again, text=f"## **{title}**\n{TEXT}\n\n", company="Acme")
                self.assertEqual((same.outcome, same.index, same.problem), (add.TRACKED, first.index, ""))
                self.assertEqual(self.files_now(), before)

    def test_the_same_advert_with_other_words_round_it_is_never_said_to_be_another(self) -> None:
        with mock.patch.object(one_advert, "advert", REAL_ADVERT):
            self.add_advert(PAGE_URL, text=f"Frontend Engineer\n{TEXT}", company="Acme")
            given = self.root / "advert.txt"
            given.write_text(f"Frontend Engineer\nShare this job\n{TEXT}\nApply now", encoding="utf-8")
            code, out, err = self.command("--text", str(given), "--company", "Acme", PAGE_URL)
        self.assertEqual((code, out.split("\t")[0]), (0, "already tracked"))
        said = " ".join(err.split())
        self.assertIn("the text you gave differs from its advert.", said)
        self.assertIn("If it is another advert, give that advert's own link and add it again.", said)
        self.assertIn("If it is the same one, the role is there already", said)

    def test_an_advert_with_no_link_of_its_own_is_added_with_a_word_after_its_page_s_link(self) -> None:
        page = "https://acme.example/careers"
        with mock.patch.object(one_advert, "advert", REAL_ADVERT):
            first = self.add_advert(page, text=f"Frontend Engineer\n{TEXT}", company="Acme")
            other = f"Product Designer\n{TEXT}"
            self.assertEqual(self.add_advert(page, text=other, company="Acme").problem, add.SAME_LINK)
            second = self.add_advert(f"{page}#designer", text=other, company="Acme")
            again = self.add_advert(f"{page}#designer", text=other, company="Acme")
        self.assertEqual((first.outcome, second.outcome), (add.ADDED, add.ADDED))
        self.assertNotEqual(first.index, second.index)
        self.assertIn(f'advert: "{page}#designer"', self.index_text(second))
        self.assertEqual((again.outcome, again.index, again.problem), (add.TRACKED, second.index, ""))

    def test_the_same_address_twice_is_added_then_tracked(self) -> None:
        code, out, _ = self.command(BOARD_URL, BOARD_URL)
        self.assertEqual(code, 0)
        self.assertEqual([line.split("\t")[0] for line in out.splitlines()], ["added", "already tracked"])

    def test_another_process_adding_it_meanwhile_counts_as_tracked(self) -> None:
        def added_meanwhile(jobs: list[dict[str, Any]], cfg: Any) -> list[dict[str, Any]]:
            self.tracked_role()
            return self.review(jobs, cfg)

        with mock.patch.object(add, "review", side_effect=added_meanwhile):
            r = self.add_advert()
        self.assertEqual(r.outcome, add.TRACKED)
        self.assertEqual(self.seen(), [])


class AddedBefore(Added):
    """A link that a card was added with before gives its role again, with nothing read, asked or written."""

    def role(self) -> Path:
        index = self.add_advert().index
        assert index is not None
        self.reviewed.clear()
        return index

    def before(self, role: str) -> add.Result:
        with mock.patch.object(one_advert, "advert", side_effect=AssertionError("read")):
            return add.added_before(self.cfg, BOARD_URL, role)

    def test_the_role_is_known_by_its_link_when_you_renamed_its_folder(self) -> None:
        index = self.role()
        renamed = index.parent.rename(index.parent.with_name("Acme, the one by the river"))
        r = self.before(index.parent.name)
        self.assertEqual((r.outcome, r.index, r.problem), (add.TRACKED, renamed / "Index.md", ""))
        self.assertEqual(self.reviewed, [])

    def test_the_role_is_known_by_its_name_when_you_corrected_its_link(self) -> None:
        index = self.role()
        text = index.read_text(encoding="utf-8")
        index.write_text(text.replace(BOARD_URL, "https://acme.example/jobs/9"), encoding="utf-8")
        self.assertEqual(self.before(index.parent.name).index, index)

    def test_an_archived_role_counts(self) -> None:
        index = self.role()
        there = roles.archive(self.cfg, index.parent) / "Index.md"
        r = self.before(index.parent.name)
        self.assertEqual((r.outcome, r.index, r.archived), (add.TRACKED, there, True))

    def test_with_no_role_left_it_fails_and_says_what_to_do(self) -> None:
        r = self.before("Acme, Engineer - UK")
        self.assertEqual((r.outcome, r.index, r.problem), (add.FAILED, None, add.ADDED_BEFORE))
        for mark in '"\\\n':  # each goes into a property as it is
            self.assertNotIn(mark, add.ADDED_BEFORE + add.SAME_LINK)

    def test_other_text_than_the_role_s_advert_is_said_to_be_another_one(self) -> None:
        code = "```python\nprint(1)\n```"
        advert = f"Frontend Engineer\n<b>{TEXT}</b> R&amp;D\n{code}\n{'word ' * (listings.MAX_ADVERT // 5)}the end"
        with mock.patch.object(one_advert, "advert", REAL_ADVERT):
            index = self.add_advert(PAGE_URL, text=advert, company="Acme").index
            assert index is not None
            for text, problem in (("", ""), (advert, ""), ("Designer\nDraw.", add.SAME_LINK)):
                with self.subTest(text[:20]):
                    r = add.added_before(self.cfg, PAGE_URL, index.parent.name, text)
                    self.assertEqual((r.outcome, r.index, r.problem), (add.TRACKED, index, problem))


class Companies(Added):
    """A company is added to your list only from a job board rolecrawl reads, and only once."""

    def companies(self) -> list[dict[str, str]]:
        return list(saved_files.load_state("companies.json", []))

    def test_a_board_is_added_once_for_two_adverts_on_it(self) -> None:
        self.adverts["https://jobs.ashbyhq.com/acme/3333-4444"] = board_advert(
            "https://jobs.ashbyhq.com/acme/3333-4444", title="Senior Frontend Engineer"
        )
        self.add_advert()
        self.add_advert("https://jobs.ashbyhq.com/acme/3333-4444")
        self.assertEqual(self.companies(), [{"ats": "ashby", "slug": "acme"}])

    def test_a_careers_page_adds_no_company_and_suggests_watchlist(self) -> None:
        self.adverts[PAGE_URL] = page_advert()
        r = self.add_advert(PAGE_URL)
        self.assertEqual(self.companies(), [])
        self.assertIn("`watchlist`", self.to_check(r))

    def test_pasted_text_on_a_board_address_adds_that_board_and_no_watchlist_hint(self) -> None:
        self.adverts[BOARD_URL] = Advert(
            Outcome.FOUND, pasted_advert(BOARD_URL).job, Route.PASTED, [], {"ats": "ashby", "slug": "acme"}
        )
        r = self.add_advert(BOARD_URL, text=TEXT)
        self.assertEqual(self.companies(), [{"ats": "ashby", "slug": "acme"}])
        self.assertNotIn("`watchlist`", self.to_check(r))

    def test_a_board_page_read_for_its_markup_adds_that_board_and_no_watchlist_hint(self) -> None:
        found = page_advert(BOARD_URL)
        self.adverts[BOARD_URL] = Advert(found.outcome, found.job, Route.CAREERS, [], {"ats": "ashby", "slug": "acme"})
        r = self.add_advert(BOARD_URL)
        self.assertEqual(self.companies(), [{"ats": "ashby", "slug": "acme"}])
        self.assertNotIn("`watchlist`", self.to_check(r))

    def test_a_board_advert_never_suggests_watchlist(self) -> None:
        r = self.add_advert()
        self.assertNotIn("`watchlist`", self.to_check(r))


class DryRun(Added):
    def test_a_dry_run_calls_no_claude_and_writes_no_note_or_state(self) -> None:
        code, out, err = self.command("--dry-run", BOARD_URL)
        self.assertEqual((code, out), (0, f"would add\t{BOARD_URL}\n"))
        self.assertEqual(self.reviewed, [])
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertFalse(self.cfg["tracker_dir"].exists())
        self.assertFalse(self.reviews.exists())
        self.assertIn("would be added", err)

    def test_a_dry_run_names_the_rule_a_run_would_drop_it_by(self) -> None:
        self.adverts[BOARD_URL] = board_advert(title="Office Manager")
        code, _, err = self.command("--dry-run", BOARD_URL)
        self.assertEqual(code, 0)
        self.assertIn("a run would have left", err)
        self.assertIn("its title has none of your job_titles", err)
        self.assertIn('title_exclude and core_title_exclude have "manager*"', err)
        self.assertIn("Nothing was written.", err)


class TheCommand(Added):
    """Results on stdout, one tab-separated line each; messages on stderr; exit codes 0, 1 and 2."""

    def assert_only_result_lines(self, out: str) -> None:
        for line in out.splitlines():
            self.assertRegex(line, RESULT_LINE)

    def test_an_added_role_prints_its_index_path_on_stdout_only(self) -> None:
        code, out, err = self.command(BOARD_URL)
        self.assertEqual(code, 0)
        index = self.cfg["roles_dir"] / "Acme, Frontend Engineer - UK" / "Index.md"
        self.assertEqual(out, f"added\t{index}\n")
        self.assertNotIn("added\t", err)

    def test_each_reading_failure_gives_its_message_and_exit_code_one(self) -> None:
        for outcome, problem in add.READ_PROBLEMS.items():
            with self.subTest(outcome):
                self.adverts[BOARD_URL] = Advert(outcome)
                code, out, err = self.command(BOARD_URL)
                self.assertEqual((code, out), (1, f"failed\t{BOARD_URL}\n"))
                self.assertIn(problem, err)
                self.assertIn("1 of 1 adverts could not be added", err)
                self.assertEqual("--text FILE" in err, outcome not in (Outcome.BAD_ADDRESS, Outcome.UNREACHED))
                self.assertEqual("Then run this again." in err, outcome == Outcome.UNREACHED)
        self.assertEqual(set(add.READ_PROBLEMS), set(Outcome) - {Outcome.FOUND})

    def test_a_private_address_says_so_and_that_it_was_not_read(self) -> None:
        problem = add.READ_PROBLEMS[Outcome.NOT_PUBLIC]
        self.assertIn("private or local network address", problem)
        self.assertIn("was not read", problem)
        self.assertNotIn("robots.txt", problem)

    def test_several_addresses_with_one_failing_tries_every_one_then_exits_one(self) -> None:
        self.adverts["https://bad.example/1"] = Advert(Outcome.NO_POSTING)
        code, out, err = self.command("https://bad.example/1", BOARD_URL)
        self.assertEqual(code, 1)
        self.assertEqual([line.split("\t")[0] for line in out.splitlines()], ["failed", "added"])
        self.assert_only_result_lines(out)
        self.assertIn("1 of 2 adverts could not be added", err)

    def test_addresses_are_read_from_stdin_skipping_blanks_and_comments(self) -> None:
        other = "https://jobs.ashbyhq.com/acme/3333-4444"
        self.adverts[other] = board_advert(other, title="Senior Frontend Engineer")
        code, out, _ = self.command("-", stdin=f"# my list\n{BOARD_URL}\n\n  {other}  \n")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), 2)
        self.assert_only_result_lines(out)

    def test_text_from_a_file_reaches_the_reader(self) -> None:
        pasted = self.root / "advert.txt"
        pasted.write_text("Frontend Engineer\n\n" + TEXT, encoding="utf-8")
        with mock.patch.object(one_advert, "advert", side_effect=lambda url, *_: pasted_advert(url)) as read:
            code, _, _ = self.command("--text", str(pasted), "--company", "Acme", PAGE_URL)
        self.assertEqual(code, 0)
        self.assertEqual(read.call_args.args, (PAGE_URL, "Frontend Engineer\n\n" + TEXT, "Acme"))

    def test_a_title_pasted_as_a_heading_is_plain_text_wherever_it_goes(self) -> None:
        pasted = self.root / "advert.txt"
        pasted.write_text(f"## Senior Platform Engineer\n\n## About the role\n\n{TEXT}\n", encoding="utf-8")
        with mock.patch.object(one_advert, "advert", REAL_ADVERT):
            code, out, _ = self.command("--text", str(pasted), "--company", "Acme", PAGE_URL)
        self.assertEqual(code, 0)
        role = Path(out.strip().split("\t")[1]).parent
        self.assertTrue(role.name.startswith("Acme, Senior Platform Engineer"), role.name)
        self.assertIn('\nrole: "Senior Platform Engineer"\n', (role / "Index.md").read_text(encoding="utf-8"))
        ad = roles.ad_text((role / "Ad.md").read_text(encoding="utf-8"))
        self.assertTrue(ad.startswith("Senior Platform Engineer\n## About the role\n"), ad)
        [verdicts] = self.reviews.glob("*_reviewed.json")
        self.assertIn('"Senior Platform Engineer"', verdicts.read_text(encoding="utf-8"))
        self.assertNotIn("## Senior", verdicts.read_text(encoding="utf-8"))
        self.assertIn("acme|senior platform engineer", self.seen())

    def test_text_from_stdin_reaches_the_reader(self) -> None:
        with mock.patch.object(one_advert, "advert", side_effect=lambda url, *_: pasted_advert(url)) as read:
            code, _, _ = self.command("--text", "-", PAGE_URL, stdin="Frontend Engineer\n" + TEXT)
        self.assertEqual(code, 0)
        self.assertEqual(read.call_args.args[1], "Frontend Engineer\n" + TEXT)

    def test_at_a_terminal_it_says_what_to_paste_and_how_to_end_it(self) -> None:
        for platform, end in (("linux", "Ctrl+D on"), ("darwin", "Ctrl+D on"), ("win32", "Ctrl+Z, then Enter, on")):
            for argv, what in ((["-"], "the links, one a line"), (["--text", "-", PAGE_URL], "the advert's text")):
                typed, err = io.StringIO(BOARD_URL + "\n"), io.StringIO()
                with (
                    self.subTest(platform=platform, argv=argv),
                    mock.patch.object(sys, "platform", platform),
                    mock.patch.object(sys, "argv", ["rolecrawl add", *argv]),
                    mock.patch.object(sys, "stdin", typed),
                    mock.patch.object(typed, "isatty", return_value=True),
                    mock.patch.dict(os.environ, {"ROLECRAWL_QUIET": "1"}),  # a wait in silence reads as a hang
                    contextlib.redirect_stderr(err),
                ):
                    add.options()
                said = " ".join(err.getvalue().split())
                self.assertIn(f"Paste {what}", said)
                self.assertIn(f"press {end} a new line", said)

    def test_text_with_several_addresses_or_with_stdin_addresses_is_a_usage_mistake(self) -> None:
        pasted = self.root / "advert.txt"
        pasted.write_text(TEXT, encoding="utf-8")
        for argv, stdin in (
            (("--text", str(pasted), BOARD_URL, PAGE_URL), ""),
            (("--text", str(pasted), "-"), BOARD_URL),
            (("--text", "-", "-"), BOARD_URL),
            (("--company", "Acme", BOARD_URL, PAGE_URL), ""),
            (("--text", str(self.root / "missing.txt"), BOARD_URL), ""),
            (("-", "-"), BOARD_URL),
            (("-",), "\n# nothing\n"),
            ((), ""),
        ):
            with self.subTest(argv):
                code, out, _ = self.command(*argv, stdin=stdin)
                self.assertEqual((code, out), (2, ""))
        self.assertEqual(self.reviewed, [])

    def test_claude_out_of_reach_skips_the_rest_and_remembers_nothing_for_that_advert(self) -> None:
        second, third = "https://jobs.ashbyhq.com/acme/3333-4444", "https://jobs.ashbyhq.com/acme/5555-6666"
        self.adverts[second] = board_advert(second, title="Senior Frontend Engineer")

        def review(jobs: list[dict[str, Any]], cfg: Any) -> list[dict[str, Any]]:
            if jobs[0]["url"] == second:
                raise llm.UnavailableError("Claude is signed out")
            return self.review(jobs, cfg)

        with mock.patch.object(add, "review", side_effect=review):
            code, out, err = self.command(BOARD_URL, second, third)
        self.assertEqual(code, 1)
        self.assertEqual([line.split("\t")[0] for line in out.splitlines()], ["added", "failed", "skipped"])
        self.assertTrue(out.splitlines()[2].endswith(third))
        self.assertIn("Claude is signed out", err)
        self.assertNotIn(second, self.seen())
        self.assertIn(BOARD_URL, self.seen())

    def test_the_day_limit_of_calls_skips_the_rest_and_names_the_setting(self) -> None:
        second = "https://jobs.ashbyhq.com/acme/3333-4444"
        self.adverts[second] = board_advert(second, title="Senior Frontend Engineer")
        with mock.patch.object(add, "review", side_effect=llm.CallLimitError(400)):
            code, out, err = self.command(BOARD_URL, second)
        self.assertEqual(code, 1)
        self.assertEqual([line.split("\t")[0] for line in out.splitlines()], ["failed", "skipped"])
        self.assertIn("today's limit of 400 calls to the AI is reached", err)
        self.assertIn("max_calls_per_day", err)
        self.assertNotIn(BOARD_URL, self.seen())

    def test_a_busy_lock_fails_that_advert_and_carries_on(self) -> None:
        real = add.already_tracked

        def busy_first(cfg: Any, j: dict[str, Any], given: str, dry_run: bool) -> Any:
            if given == "https://busy.example/1":
                raise StateBusyError("Another rolecrawl process held the lock. Try again in a minute.")
            return real(cfg, j, given, dry_run)

        self.adverts["https://busy.example/1"] = page_advert("https://busy.example/1", title="Web Engineer")
        with mock.patch.object(add, "already_tracked", side_effect=busy_first):
            code, out, err = self.command("https://busy.example/1", BOARD_URL)
        self.assertEqual(code, 1)
        self.assertEqual([line.split("\t")[0] for line in out.splitlines()], ["failed", "added"])
        self.assertIn("Try again in a minute", err)

    def test_a_stop_before_work_prints_no_result_line(self) -> None:
        with mock.patch.object(run, "stop_for_flat_notes", side_effect=SystemExit("old layout")):
            code, out, err = self.command(BOARD_URL)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("old layout", err)


class TheBoardHint(Added):
    """While your board has no To add column, the command says on stderr how to add one, and only there."""

    def test_a_board_without_the_to_add_column_gets_a_hint_on_stderr(self) -> None:
        from rolecrawl import tracker

        self.cfg["tracker_dir"].mkdir(parents=True, exist_ok=True)
        base = self.cfg["tracker_dir"] / tracker.BASE
        base.write_text(tracker.base_for(self.cfg).replace('      - "To add"\n', ""), encoding="utf-8")
        code, out, err = self.command(BOARD_URL)
        self.assertEqual(code, 0)
        self.assertIn("Your board has no To add column yet.", err)
        self.assertNotIn("To add column", out)

    def test_a_board_with_the_to_add_column_or_no_board_gets_no_hint(self) -> None:
        from rolecrawl import tracker

        _, _, err = self.command(BOARD_URL)
        self.assertNotIn("To add column", err)
        base = self.cfg["tracker_dir"] / tracker.BASE
        base.write_text(tracker.base_for(self.cfg), encoding="utf-8")
        _, _, err = self.command(BOARD_URL)
        self.assertNotIn("To add column", err)
        base.rename(base.with_name(tracker.EARLIER_BASE))  # a board under its earlier name, saved by Obsidian unquoted
        old = base.with_name(tracker.EARLIER_BASE)
        old.write_text(as_obsidian_saves(old.read_text(encoding="utf-8")), encoding="utf-8")
        _, _, err = self.command(BOARD_URL)
        self.assertNotIn("To add column", err)
