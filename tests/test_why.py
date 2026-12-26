"""Tests for `why`: what became of an advert, from the files that each step leaves."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import shutil
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    changes,
    cli,
    gate,
    job_boards,
    listings,
    liveness,
    names,
    rename,
    roles,
    saved_files,
    settings_file,
    ui,
    unfinished_notes,
    web,
    why,
)

from .support import CFG, listing, only_in_cloud

TODAY = "2026-12-24"
YESTERDAY = "2026-12-23"


class Fixture(unittest.TestCase):
    """A tracker, a bin and the files of a run, all in a folder of the test's own."""

    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cfg = CFG | {
            "roles_dir": self.root / "Roles",
            "tracker_dir": self.root,
            "runs_dir": self.root / "Runs",
            "apps_dir": self.root / "Applications",
        }
        self.listings, self.reviews = self.root / "listings", self.root / "reviews"
        for folder in (self.listings, self.reviews, self.root / "Roles"):
            folder.mkdir()
        self.seen: list[str] = []
        for patch in (
            mock.patch.object(why, "LISTINGS", self.listings),
            mock.patch.object(why, "REVIEWS", self.reviews),
            mock.patch.object(saved_files, "today", return_value=TODAY),
            mock.patch.object(why, "date", mock.Mock(wraps=date, today=lambda: date.fromisoformat(TODAY))),
            mock.patch.object(
                saved_files,
                "load_state",
                side_effect=lambda name, default: self.seen if name == "seen.json" else default,
            ),
            mock.patch.object(settings_file, "config", side_effect=lambda: self.cfg),
            mock.patch.object(job_boards, "load_companies", return_value=[{"ats": "ashby", "slug": "hopper"}]),
        ):
            self.enterContext(patch)

    def advert(self, co: str = "Jura", title: str = "Frontend Engineer", n: int = 1, **more: Any) -> dict[str, Any]:
        """An advert that gets through every rule, unless `more` says otherwise."""
        found = {"co": co, "title": title, "loc": "Remote, UK", "url": f"https://jobs.example.com/{co.lower()}/{n:06}"}
        return listing(**(found | more))

    def run_of(self, *adverts: dict[str, Any], day: str = TODAY, known: set[str] | None = None) -> None:
        """What a run of that day leaves: its adverts, and what the rules dropped."""
        drops: list[dict[str, Any]] = []
        gate.gate([dict(a) for a in adverts], self.cfg, set(self.seen), known or set(), drops)
        (self.listings / f"{day}_listings.json").write_text(json.dumps(adverts), encoding="utf-8")
        lines = "\n".join(json.dumps(d) for d in drops)
        (self.listings / f"{day}_discards.jsonl").write_text(lines, encoding="utf-8")

    def judged(self, advert: dict[str, Any], day: str = TODAY, **verdict: Any) -> None:
        verdict = {"decision": "exclude", "skills_fit": "Medium", "reason": "It asks for Rust."} | verdict
        (self.reviews / f"{day}_reviewed.json").write_text(
            json.dumps([advert | {"verdict": verdict}]), encoding="utf-8"
        )

    def role(self, name: str = "Jura, Frontend Engineer - UK", folder: str = "Roles", **props: str) -> Path:
        company, title = name.partition(" - ")[0].split(", ")
        known = {"company": company, "role": title, "status": names.SHORTLISTED, "found": YESTERDAY} | props
        index = self.root / folder / name / f"{roles.INDEX}.md"
        index.parent.mkdir(parents=True)
        lines = "\n".join(f'{key}: "{value}"' for key, value in known.items())
        index.write_text(f"---\n{lines}\n---\n", encoding="utf-8")
        return index

    def why(self, *words: str) -> str:
        """What `why` prints, on one line, for a run that found something."""
        out, said = io.StringIO(), io.StringIO()
        argv = mock.patch.object(sys, "argv", ["rolecrawl why", *words])
        with argv, contextlib.redirect_stdout(out), contextlib.redirect_stderr(said):
            why.main()
        self.assertIn("Looking through your board", said.getvalue())  # said first, as a day's adverts can be 350 MB
        return " ".join(out.getvalue().split())

    def nothing(self, *words: str) -> str:
        """The stop of a `why` that found nothing."""
        argv, quiet = (
            mock.patch.object(sys, "argv", ["rolecrawl why", *words]),
            contextlib.redirect_stderr(io.StringIO()),
        )
        with argv, quiet, self.assertRaises(SystemExit) as stop:
            why.main()
        self.assertIsInstance(stop.exception.code, str)  # so it exits with code 1
        return str(stop.exception.code)


class LeftOutByARule(Fixture):
    """An advert that your rules dropped."""

    def test_the_setting_and_the_entry_are_named_with_how_to_let_it_through(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer"))
        said = self.why("Jura")
        self.assertIn("Jura, Junior Frontend Engineer (Remote, UK): not on your board", said)
        self.assertIn("left it out today, before the AI read it:", said)
        self.assertIn('title_exclude has "junior"', said.replace("core_title_exclude and ", "").replace("have", "has"))
        self.assertIn("To let adverts like it through, change", said)
        self.assertIn("rolecrawl add https://jobs.example.com/jura/000001", said)

    def test_one_setting_that_init_asks_for_is_changed_there(self) -> None:
        self.run_of(self.advert(n=1, salary="£20,000", title="Web Engineer"), self.advert(n=2, loc="Hybrid, Paris"))
        with mock.patch.object(gate, "broken", return_value=[gate.Broken("pay under floor", "salary_floor")]):
            self.assertIn("change salary_floor: run ", self.why("Jura Web"))
        with mock.patch.object(gate, "broken", return_value=[gate.Broken("not remote", "work_setup")]):
            self.assertIn(f"change work_setup in {ui.short(settings_file.config_path())}.", self.why("Jura Web"))

    def test_every_rule_it_breaks_is_named(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer", loc="Paris, France"))
        said = self.why("Jura")
        self.assertIn("Your rules left it out today", said)
        self.assertIn("By your settings now, it breaks these too:", said)
        self.assertIn('"junior"', said)
        self.assertIn("it is closed to people where you live", said)
        self.assertNotIn("To let adverts like it through", said)  # it would still be closed to you

    def test_a_place_no_setting_changes_is_said_to_be_one(self) -> None:
        self.run_of(self.advert(loc="Paris, France"))
        self.assertIn("No setting changes that.", self.why("Jura"))

    def test_an_advert_with_no_place_is_not_said_to_be_about_where_you_live(self) -> None:
        self.run_of(self.advert(loc=""))
        said = self.why("Jura")
        self.assertIn("it gives no location", said)
        self.assertNotIn("where you live", said)

    def test_after_a_change_of_settings_it_says_that_the_advert_gets_through(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer"))
        self.cfg = self.cfg | {"title_exclude": [], "core_title_exclude": []}
        said = self.why("Jura")
        self.assertIn("With your settings as they are now, it gets through.", said)
        self.assertIn('have "junior"', said)  # what is on record comes first
        self.assertIn("The next run can take it, if the job is still listed.", said)

    def test_an_advert_that_gets_through_now_and_was_read_before_is_passed_over(self) -> None:
        advert = self.advert(title="Junior Frontend Engineer")
        self.run_of(advert)
        self.seen = [listings.key(advert)]
        self.cfg = self.cfg | {"title_exclude": [], "core_title_exclude": []}
        said = self.why("Jura")
        self.assertIn("The AI has read an advert of this company and title before, so a run passes over it.", said)
        self.assertNotIn("The next run", said)

    def test_the_rule_on_record_is_named_when_another_would_leave_it_out_now(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer", salary="£20,000"))
        self.cfg = self.cfg | {"title_exclude": [], "core_title_exclude": [], "advert_must_mention": ["cobol"]}
        listings = json.loads((self.listings / f"{TODAY}_listings.json").read_text(encoding="utf-8"))
        listings[0]["text"] = "We write React. " * 60
        (self.listings / f"{TODAY}_listings.json").write_text(json.dumps(listings), encoding="utf-8")
        said = self.why("Jura")
        self.assertIn('have "junior" By your settings now, this leaves it out:', said)
        self.assertIn("change advert_must_mention in", said)

    def test_an_excluded_title_is_not_said_to_be_none_of_yours(self) -> None:
        self.run_of(*(self.advert(n=n, title=f"Junior Frontend Engineer {n}") for n in range(8)))
        said = self.why("Jura")
        self.assertNotIn("none of your job_titles", said)
        self.assertIn('have "junior"', said)

    def test_adverts_from_a_file_have_their_first_rule_alone_on_record(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer", loc="Paris, France"))
        (self.listings / f"{TODAY}_listings.json").write_text("[]", encoding="utf-8")
        said = self.why("Jura")
        self.assertIn("That is the first rule it broke.", said)
        self.assertNotIn("where you live", said)

    def test_a_file_of_an_older_version_gives_the_rule_alone(self) -> None:
        line = {
            "rule": "location",
            "co": "Jura",
            "title": "Frontend Engineer",
            "loc": "Mars",
            "url": "https://a.example/1",
        }
        (self.listings / f"{TODAY}_discards.jsonl").write_text(json.dumps(line), encoding="utf-8")
        self.assertIn('your rule "location" left it out', self.why("Jura"))

    def test_a_job_listed_twice_gives_the_listing_that_was_taken(self) -> None:
        self.run_of(self.advert(n=1), self.advert(n=2))
        said = self.why("https://jobs.example.com/jura/000002")
        self.assertIn("listed twice today, and the run took the other: https://jobs.example.com/jura/000001", said)

    def test_an_advert_that_two_searches_found_is_not_listed_twice_with_itself(self) -> None:
        for again in (self.advert(), self.advert(loc="Remote, United Kingdom")):  # one address can have two places
            with self.subTest(again["loc"]):
                self.run_of(self.advert(), again)
                for asked in ("Jura", "https://jobs.example.com/jura/000001"):
                    said = self.why(asked)
                    self.assertNotIn("listed twice", said)
                    self.assertIn("not read by the AI yet", said)

    def test_an_older_days_list_is_not_read_for_a_listing_that_a_later_day_speaks_of(self) -> None:
        for day in (YESTERDAY, TODAY):  # each can be 500 MB, which takes seconds on a small server
            self.run_of(self.advert(n=1), self.advert(n=2), day=day)
        with mock.patch.object(why, "read_list", side_effect=why.read_list) as read:
            self.assertIn("listed twice today", self.why("https://jobs.example.com/jura/000002"))
        self.assertNotIn(self.listings / f"{YESTERDAY}_listings.json", [call.args[0] for call in read.call_args_list])

    def test_a_place_that_only_an_older_day_kept_is_left_out_once_a_later_day_speaks_of_its_address(self) -> None:
        here, other = self.advert(), self.advert(loc="Remote, United Kingdom")
        self.run_of(here, other, day=YESTERDAY)
        self.run_of(self.advert(n=2), other)
        said = self.why("https://jobs.example.com/jura/000001")
        self.assertIn("listed twice today", said)
        self.assertNotIn("not read by the AI yet", said)

    def test_what_several_days_name_is_worked_out_once(self) -> None:
        for day in (YESTERDAY, TODAY):
            self.run_of(*(self.advert(title=f"Junior Frontend Engineer {n}", n=n) for n in range(5)), day=day)
        for asked, worked_out in (("Jura", why.in_words), ("https://jobs.example.com/jura/000001", why.same_page)):
            with self.subTest(asked):
                worked_out.cache_clear()
                self.why(asked)
                self.assertEqual(worked_out.cache_info().misses, 5)

    def test_the_last_day_counts(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer"), day=YESTERDAY)
        self.assertIn("left it out yesterday", self.why("Jura"))
        self.run_of(self.advert(title="Junior Frontend Engineer"))
        self.assertIn("left it out today", self.why("Jura"))


class ReadByTheAI(Fixture):
    """An advert that got through the rules."""

    def test_the_reason_is_quoted(self) -> None:
        self.judged(self.advert(), day="2026-12-03")
        said = self.why("Jura")
        self.assertIn("The AI read it on 3 December, and left it out.", said)
        self.assertIn('Its reason: "It asks for Rust."', said)

    def test_a_reason_reaches_the_terminal_without_control_characters(self) -> None:
        self.judged(self.advert(), reason="Red \x1b[31mtext.")
        self.assertNotIn("\x1b", self.why("Jura"))

    def test_an_advert_can_forge_no_line_and_turn_none_round(self) -> None:
        self.judged(self.advert(title="Engineer\n  ok Acme, a forged line\u202e", loc="Remote\u2066, UK"))
        out = io.StringIO()
        argv = mock.patch.object(sys, "argv", ["rolecrawl why", "Jura"])
        with argv, contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            why.main()
        self.assertTrue(
            out.getvalue().startswith("Jura, Engineer   ok Acme, a forged line (Remote, UK)"), out.getvalue()
        )
        for mark in "\u202e\u2066":
            self.assertNotIn(mark, out.getvalue())

    def test_a_fit_under_your_least_is_said_with_the_setting(self) -> None:
        self.cfg = self.cfg | {"tracker_min_fit": "Medium"}
        self.judged(self.advert(), decision="include", skills_fit="Low")
        said = self.why("Jura")
        self.assertIn("Your fit: Low. As tracker_min_fit is now, a run adds none under Medium.", said)
        self.assertNotIn("change tracker_min_fit", said)  # it cannot be Low, and a run would stop at that
        self.cfg = self.cfg | {"tracker_min_fit": "High"}
        self.judged(self.advert(), decision="include", skills_fit="Medium")
        self.assertIn("To have such roles added, change tracker_min_fit", self.why("Jura"))

    def test_a_failed_review_says_that_the_next_run_tries_again(self) -> None:
        self.judged(self.advert(), decision="error", fault="SLOW", reason="no answer within 300 seconds")
        said = self.why("Jura")
        self.assertIn("Its review failed today: the AI took too long to answer.", said)
        self.assertIn("A run tries it again while the job is listed.", said)

    def test_an_advert_the_ai_declined_twice_is_said_to_be_left_at_that(self) -> None:
        advert = self.advert(times_declined=2)
        self.seen = [advert["url"], listings.key(advert)]
        self.judged(advert, decision="error", fault="REFUSED")
        said = self.why("Jura")
        self.assertIn("Its review failed today: the AI declined to answer. That was the second time", said)
        self.assertNotIn("has read", said)

    def test_a_chosen_role_that_is_gone_is_said_to_be_so_without_a_cause(self) -> None:
        advert = self.advert()
        self.judged(advert, decision="include", skills_fit="High")
        self.seen = [advert["url"], listings.key(advert)]
        said = self.why("Jura")
        self.assertIn("The AI chose it today. It is in neither your tracker nor its archive now", said)
        self.assertNotIn("deleted", said)

    def test_one_chosen_under_the_highest_fit_may_have_been_left_out_by_the_setting_of_that_day(self) -> None:
        advert = self.advert()
        self.judged(advert, day=YESTERDAY, decision="include", skills_fit="Medium")
        self.seen = [advert["url"], listings.key(advert)]
        self.cfg = self.cfg | {"tracker_min_fit": "Medium"}
        said = self.why("Jura")
        self.assertIn("left out then if tracker_min_fit was higher that day. No note of that day's runs", said)
        self.assertNotIn("no file says why", said)
        (self.root / "Runs").mkdir()
        (self.root / "Runs" / f"{YESTERDAY}-1800.md").write_text("## Borderline, not added", encoding="utf-8")
        self.assertRegex(self.why("Jura"), f"which the note of its run says: .*{YESTERDAY}-1800\\.md")

    def test_a_choice_of_a_run_that_did_not_finish_is_no_role_that_is_gone(self) -> None:
        self.judged(self.advert(), decision="include", skills_fit="High")
        said = self.why("Jura")
        self.assertIn("that run did not finish with it, as after a dry run or a stop", said)
        self.assertNotIn("nor its archive", said)

    def test_a_role_you_added_yourself_is_never_said_to_be_left_out(self) -> None:
        self.judged(self.advert(by_hand=True), decision="exclude", skills_fit="Low")
        said = self.why("Jura")
        self.assertIn("You added it today. It is in neither your tracker nor its archive now", said)
        self.assertNotIn("left it out", said)

    def test_an_advert_seen_before_gives_what_the_ai_said_then(self) -> None:
        self.judged(self.advert(n=1), day="2026-12-03")
        again = self.advert(n=2)
        self.seen = [listings.key(again)]
        self.run_of(again)
        said = self.why("https://jobs.example.com/jura/000002")
        self.assertIn("The AI read it on 3 December, and left it out.", said)
        self.assertIn("The AI has read an advert of this company and title before", said)
        self.assertIn("What it read was at another link: https://jobs.example.com/jura/000001", said)
        self.assertNotIn("until its text changes", said)  # a run looks for changes by the link alone

    def test_an_advert_seen_before_whose_verdict_is_gone_says_so_much(self) -> None:
        advert = self.advert()
        self.seen = [advert["url"]]
        self.run_of(advert)
        said = self.why("Jura")
        self.assertIn("The AI has read it before, so a run passes over it until its text changes.", said)

    def test_an_advert_passed_over_says_so_when_your_rules_leave_it_out_too(self) -> None:
        self.judged(self.advert(n=1), day="2026-12-03")
        again = self.advert(n=2, loc="Paris, France")
        self.seen = [listings.key(again)]
        self.run_of(again)
        said = self.why("https://jobs.example.com/jura/000002")
        self.assertRegex(said, "By your settings now, this leaves it out too: . it is closed to people where you live")
        self.assertIn('Its reason: "It asks for Rust."', said)

    def test_an_advert_whose_text_changed_since_the_ai_read_it_is_not_passed_over(self) -> None:
        advert = self.advert()
        self.seen = [advert["url"], listings.key(advert)]
        self.run_of(advert)
        for prints, said in (({}, "has read it before"), ({advert["url"]: {"fp": "x"}}, "The next run can take it")):
            with self.subTest(said), mock.patch.object(changes, "load", return_value=prints):
                self.assertIn(said, self.why("Jura"))

    def test_an_edited_advert_is_never_passed_over_whatever_came_of_it(self) -> None:
        advert = self.advert()
        self.seen = [advert["url"], listings.key(advert)]
        self.enterContext(
            mock.patch.object(changes, "load", return_value={advert["url"]: {"fp": "of its text before"}})
        )
        for verdict, then in (
            ({"decision": "error", "fault": "SLOW"}, "A run tries it again while the job is listed."),
            ({"decision": "include", "skills_fit": "High"}, "that run did not finish with it"),
        ):
            with self.subTest(verdict):
                self.judged(advert, **verdict)
                said = self.why("Jura")
                self.assertIn(then, said)
                self.assertNotIn("read it before", said)
                self.assertNotIn("nor its archive", said)
        (self.reviews / f"{TODAY}_reviewed.json").unlink()
        advert = advert | {"title": "Junior Frontend Engineer", "edited": True}
        self.run_of(advert)
        self.cfg = self.cfg | {"title_exclude": [], "core_title_exclude": []}
        said = self.why("Jura")
        self.assertIn("it gets through. The next run can take it", said)
        self.assertNotIn("passes over it", said)

    def test_a_verdict_from_before_the_last_reading_is_no_edited_advert(self) -> None:
        advert = self.advert()
        self.seen = [advert["url"], listings.key(advert)]
        since = {advert["url"]: {"fp": "of its text since", "date": TODAY}}
        self.enterContext(mock.patch.object(changes, "load", return_value=since))
        for verdict, untrue in (
            ({"decision": "error", "fault": "SLOW"}, "A run tries it again"),
            ({"decision": "include", "skills_fit": "High"}, "that run did not finish with it"),
        ):
            with self.subTest(verdict):
                self.judged(advert, day=YESTERDAY, **verdict)
                self.assertNotIn(untrue, self.why("Jura"))

    def test_one_listed_for_several_places_is_edited_only_when_none_of_them_is_what_was_read(self) -> None:
        copies = [self.advert(loc=place) for place in ("Remote, UK", "Remote, Ireland")]
        self.seen = [copies[0]["url"], listings.key(copies[0])]
        read = {copies[0]["url"]: {"fp": listings.fingerprint(copies[1]), "date": YESTERDAY}}
        self.enterContext(mock.patch.object(changes, "load", return_value=read))
        self.run_of(*copies)
        self.assertIn("has read it before", self.why("Jura"))

    def test_one_to_be_read_again_is_held_to_your_settings_of_now(self) -> None:
        for verdict in ({"decision": "error", "fault": "SLOW"}, {"decision": "include", "skills_fit": "High"}):
            with self.subTest(verdict):
                self.judged(self.advert(title="Junior Frontend Engineer"), **verdict)
                said = self.why("Jura")
                self.assertIn("By your settings now, this leaves it out: ", said)
                self.assertIn('have "junior"', said)
                self.assertNotIn("A run tries it again", said)
                self.assertNotIn("The next run can take it", said)

    def test_one_that_is_listed_again_is_not_said_to_be_gone(self) -> None:
        self.judged(self.advert(), day=YESTERDAY, decision="include", skills_fit="High")
        for listed, says in (
            (self.advert(), "It was listed today too. The next run can take it"),
            (self.advert(co="Kelp"), "The adverts of today do not have it."),
            (self.advert(n=2), "It was listed today too. The next run can take it"),  # the same job, at another address
        ):
            with self.subTest(says):
                self.run_of(listed)
                self.assertIn(says, self.why("Jura"))

    def test_the_next_run_is_promised_only_what_your_rules_let_through_in_the_newest_list(self) -> None:
        self.judged(self.advert(), day=YESTERDAY, decision="include", skills_fit="High")
        for listed, says in (
            (self.advert(n=2, loc="Remote, US"), "The adverts of today do not have it."),  # the job, for elsewhere
            (self.advert(text="Office only. " * 30, loc="Paris, France"), "your settings leave it out as it is there"),
        ):
            with self.subTest(says):
                self.run_of(listed)
                said = self.why("Jura")
                self.assertIn(says, said)
                self.assertNotIn("The next run can take it", said)

    def test_an_advert_over_the_limit_is_not_read_yet(self) -> None:
        self.run_of(self.advert())
        said = self.why("Jura")
        self.assertIn("Jura, Frontend Engineer (Remote, UK): not read by the AI yet", said)
        self.assertIn(f"{self.cfg['max_reviews_per_run']} by your max_reviews_per_run, or fewer with --limit", said)
        self.assertIn("or the run stopped early or had --no-review", said)  # which of them it was is not on record
        self.assertIn("The next run can take it, if the job is still listed.", said)

    def test_an_advert_that_a_newer_list_does_not_have_waits_for_nothing(self) -> None:
        self.run_of(self.advert(), day=YESTERDAY)
        self.run_of(self.advert(co="Kelp"))
        said = self.why("Jura")
        self.assertIn("It was last seen yesterday. The adverts of today do not have it.", said)
        self.assertNotIn("The next run", said)

    def test_a_run_that_stopped_before_its_rules_is_judged_now(self) -> None:
        self.run_of(self.advert(loc="Paris, France"))
        (self.listings / f"{TODAY}_discards.jsonl").unlink()
        self.assertIn("It was listed today. By your settings now, this leaves it out:", self.why("Jura"))


class InTheTracker(Fixture):
    """An advert that became a role, and a card you added."""

    def test_a_role_on_the_board_gives_its_column_and_its_note(self) -> None:
        self.role(skills="High", values="Medium")
        self.run_of(self.advert())  # listed still, and told of once
        said = self.why("Jura")
        self.assertIn("Jura, Frontend Engineer - UK: on your board, at Shortlisted", said)
        self.assertIn("Added yesterday, rated skills High and values Medium.", said)
        self.assertEqual(said.count("Jura, Frontend Engineer"), 2)  # its headline, and the path of its note

    def test_a_role_on_no_column_says_so(self) -> None:
        self.role(status="Aplied")
        self.assertIn('The board does not show it: its status is "Aplied". Did you mean Applied?', self.why("Jura"))

    def test_a_role_whose_note_cannot_be_read_is_known_by_its_folder(self) -> None:
        index = self.role()
        self.judged(self.advert(), decision="include", skills_fit="High")
        with only_in_cloud({index}):
            said = self.why("Jura")
        self.assertIn("Jura, Frontend Engineer - UK: in your tracker Its note is only in the cloud or cannot be", said)
        self.assertEqual(said.count(": not on your board"), 0)
        shutil.rmtree(index.parent)
        archived = self.role(folder="Archive")
        with only_in_cloud({archived}):
            self.assertIn("Jura, Frontend Engineer - UK: in your archive Its note is only in", self.why("Jura"))

    def test_a_note_only_in_the_cloud_is_not_read(self) -> None:
        index = self.role()
        with only_in_cloud({index}), mock.patch.object(why, "readable", side_effect=AssertionError("a read")):
            self.assertIn("only in the cloud", self.why("Jura"))

    def test_a_role_is_told_of_for_each_link_it_has_been_found_at(self) -> None:
        index = self.role(advert="https://jobs.example.com/jura/000001")
        note = index.read_text(encoding="utf-8")
        found = f"- **{liveness.FOUND_ON}:** [A feed](https://feed.example/jobs/77)"
        page = "- **Employer's own page:** [Jura](https://jura.example/careers/frontend). The text is from there."
        index.write_text(f"{note}\n## {roles.DETAILS}\n\n{found}\n{page}\n", encoding="utf-8")
        self.run_of(self.advert(n=2, loc="Remote, Scotland"), known={listings.key(self.advert())})
        for link in (
            "https://jobs.example.com/jura/000001",
            "https://feed.example/jobs/77?utm_source=mail",
            "https://jura.example/careers/frontend",
            "https://jobs.example.com/jura/000002",
        ):
            with self.subTest(link):
                said = self.why(link)
                self.assertIn("Jura, Frontend Engineer - UK: on your board, at Shortlisted", said)
                another = "The link is of a listing of the same job (Remote, Scotland)."
                self.assertEqual(another in said, link.endswith("2"))

    def test_a_role_is_known_by_its_company_however_a_job_board_writes_it(self) -> None:
        self.role("Acme Health, Frontend Engineer - UK")
        advert = self.advert(co="acmehealth")
        self.seen = [advert["url"], listings.key(advert)]
        self.judged(advert, decision="include", skills_fit="High", company_name="Acme Health")
        self.run_of(advert)
        for asked in ("Acme Health", "acmehealth", advert["url"]):
            with self.subTest(asked):
                said = self.why(asked)
                self.assertIn("on your board, at Shortlisted", said)
                self.assertNotIn("not on your board", said)

    def test_a_role_you_passed_on_gives_your_reason_and_the_way_back(self) -> None:
        self.role(folder="Archive", status=names.NOT_APPLYING, dealbreaker="Too far")
        said = self.why("Jura")
        self.assertIn("in your archive", said)
        self.assertIn("You passed on it: Too far.", said)
        self.assertIn('restore "Jura, Frontend Engineer - UK"', said)

    def test_a_name_in_a_command_can_run_nothing_in_a_shell(self) -> None:
        name = "Jura $(id) `id`, It's !! Engineer"
        (self.root / "Archive" / name).mkdir(parents=True)
        (self.root / "Archive" / name / f"{roles.INDEX}.md").write_text("---\nstatus: x\n---\n", encoding="utf-8")
        with mock.patch.object(sys, "platform", "linux"):
            said = self.why("Jura")
        self.assertEqual(shlex.split(said.partition(" restore ")[2]), [name])

    def test_a_card_you_added_gives_where_it_is(self) -> None:
        card = f"---\nstatus: {names.ADD_FAILED}\n{names.ADVERT.key}: https://jobs.example.com/jura/000001\n---\n"
        (self.root / "Roles" / "Jura.md").write_text(card, encoding="utf-8")
        self.assertIn(f"Jura: a card of yours, at {names.ADD_FAILED}", self.why("Jura"))
        self.assertIn(f"at {names.ADD_FAILED}", self.why("https://jobs.example.com/jura/000001"))

    def test_a_card_that_could_not_be_added_gives_the_reason_and_a_misspelt_one_its_status(self) -> None:
        card = f"---\nstatus: {names.ADD_FAILED}\n{names.WHY_FAILED.key}: The page is gone.\n---\n"
        (self.root / "Roles" / "Jura.md").write_text(card, encoding="utf-8")
        self.assertIn("It could not be added: The page is gone. Its card:", self.why("Jura"))
        slip = f"---\nstatus: To ad\n{names.ADVERT.key}: https://jobs.example.com/jura/000001\n---\n"
        (self.root / "Roles" / "Jura.md").write_text(slip, encoding="utf-8")
        said = self.why("Jura")
        self.assertIn("a card of yours, on no column", said)
        self.assertIn('its status is "To ad"', said)

    def test_a_card_only_in_the_cloud_is_known_by_its_name(self) -> None:
        card = self.root / "Roles" / "Jura.md"
        card.write_text("---\nstatus: To add\n---\n", encoding="utf-8")
        with only_in_cloud({card}):
            self.assertIn("Jura: in your tracker Its note is only in the cloud", self.why("Jura"))

    def test_a_vault_that_is_away_is_no_empty_board(self) -> None:
        self.run_of(self.advert(title="Junior Frontend Engineer"))
        shutil.rmtree(self.root / "Roles")
        gone = self.cfg | {"vault": self.root / "gone"}
        with mock.patch.object(cards, "any_known", return_value=True), mock.patch.object(self, "cfg", gone):
            said = self.nothing("Jura")
        self.assertIn("so your board could not be looked at", said)
        self.assertIn("connect it", said)

    def test_the_bin_is_looked_in_for_a_role_and_without_one(self) -> None:
        item = binned.folder(self.cfg) / "Jura, Frontend Engineer - UK" / "2026-12-23-193500 CV and cover letter"
        item.mkdir(parents=True)
        said = self.why("Jura")
        self.assertIn("Jura, Frontend Engineer - UK: in the bin", said)
        self.assertIn("CV and cover letter, put there yesterday.", said)
        self.role()
        said = self.why("Jura")
        self.assertIn("on your board, at Shortlisted", said)
        self.assertIn("In the bin: CV and cover letter, put there yesterday.", said)


class WhatIsAskedFor(Fixture):
    """A link, a company, or words of a title too."""

    def test_a_link_is_known_with_more_after_it_and_without_its_start(self) -> None:
        self.run_of(self.advert(), self.advert(co="Kelp", n=2))
        for link in ("https://jobs.example.com/jura/000001/apply?src=mail", "jobs.example.com/jura/000001"):
            with self.subTest(link):
                said = self.why(link)
                self.assertIn("Jura, Frontend Engineer", said)
                self.assertNotIn("Kelp", said)

    def test_a_link_whose_query_names_the_job_fits_that_job_alone(self) -> None:
        posts = [
            self.advert(co=co, url=f"https://news.example.com/item?id={n}", title=title)
            for co, title, n in (("Jura", "Frontend Engineer", 1), ("Kelp", "Web Engineer", 2))
        ]
        self.run_of(*posts)
        self.assertIn("Kelp, Web Engineer", self.why("https://news.example.com/item?id=2&utm_source=mail"))
        for link in ("https://news.example.com/item?id=3", "https://news.example.com/item"):
            with self.subTest(link):
                self.assertIn("Nothing is known", self.nothing(link))

    def test_a_number_that_a_whole_site_shares_names_no_job(self) -> None:
        self.run_of(self.advert(url="https://jobs.example.com/123456/999991"))
        self.assertIn("Nothing is known", self.nothing("https://jobs.example.com/123456/888881"))
        self.assertIn("Jura", self.why("https://jobs.example.com/123456/999991/apply"))

    def test_a_name_is_found_with_and_without_its_accents(self) -> None:
        self.run_of(self.advert(co="societegenerale"), self.advert(co="Ørsted", n=2))
        self.assertIn("societegenerale, Frontend Engineer", self.why("Société Générale"))
        self.assertIn("Ørsted, Frontend Engineer", self.why("orsted"))

    def test_a_company_is_found_however_its_job_board_writes_it(self) -> None:
        self.run_of(self.advert(co="trading212"), self.advert(co="Kelp", n=2, title="Trading Engineer"))
        for words in (["Trading 212"], ["trading", "212", "frontend"], ["TRADING"]):
            with self.subTest(words):
                said = self.why(*words)
                self.assertIn("trading212, Frontend Engineer", said)
                self.assertNotIn("Kelp", said)  # a company that fits leaves out what a word of a title does

    def test_a_name_fits_only_from_the_start_of_a_word(self) -> None:
        self.run_of(self.advert(co="Charm"))
        self.assertIn("Nothing is known", self.nothing("arm"))

    def test_all_that_fit_are_listed_with_the_newest_first(self) -> None:
        self.judged(self.advert(n=1, title="Web Engineer"), day="2026-12-03")
        self.run_of(self.advert(n=2, title="Junior Frontend Engineer"))
        said = self.why("Jura")
        self.assertLess(said.index("Junior Frontend Engineer"), said.index("Web Engineer"))

    def test_many_get_a_line_each_and_one_job_in_many_places_a_single_one(self) -> None:
        places = ("France", "Spain", "Greece", "Italy", "Norway", "Poland")
        self.run_of(*(self.advert(n=n, loc=place) for n, place in enumerate(places)), self.advert(n=9))
        said = self.why("Jura")
        self.assertIn("Jura, Frontend Engineer (6 listings): it is closed to people where you live", said)
        self.assertIn('"France", "Spain", "Greece", "Italy", "Norway" and "Poland"', said)
        self.assertIn("(Remote, UK): not read by the AI yet", said)

    def test_a_long_list_is_cut_at_a_terminal_and_whole_in_a_pipe(self) -> None:
        self.run_of(*(self.advert(n=n, title=f"Frontend Engineer {n}") for n in range(30)))
        self.assertEqual(self.why("Jura").count("not read by the AI yet"), 30)
        with mock.patch.object(ui, "watched", return_value=True):
            said = self.why("Jura")
        self.assertEqual(said.count("not read by the AI yet"), why.LISTED)
        self.assertIn("5 more are not listed. For one alone, add words of its title:", said)

    def test_adverts_with_none_of_your_titles_are_counted(self) -> None:
        others = [self.advert(n=n, title=f"Accountant {n}") for n in range(2, 9)]
        self.run_of(self.advert(), *others)
        said = self.why("Jura")
        self.assertIn("7 more adverts were left out for a title with none of your job_titles, such as", said)
        self.assertIn('why "Jura <words>"', said)
        self.assertIn("its title has none of your job_titles", self.why("Jura Accountant 3"))

    def test_a_link_in_a_command_can_run_nothing_in_a_shell(self) -> None:
        for link in (
            "https://a.example/x?a=1&b=2",
            "https://a.example/$(id)`id`\"; id 'x' \\ !!",
            "https://a.example/x,--draft",
            "https://a.example/x",
        ):
            with self.subTest(link):
                (one,) = shlex.split(why.typed(link))
                self.assertNotRegex(one, r"[$`\"'\\! ]")
        self.assertEqual(why.typed("https://a.example/x"), "https://a.example/x")
        self.assertEqual(why.typed("https://a.example/x,--draft"), '"https://a.example/x,--draft"')  # two in PowerShell
        self.assertEqual(why.typed("https://a.example/x?a=1&b=2"), '"https://a.example/x?a=1&b=2"')

    def test_a_link_that_is_no_address_stops_nothing(self) -> None:
        self.run_of(self.advert(url="http://[", title="Junior Frontend Engineer"))
        said = self.why("Jura")
        self.assertIn('"junior"', said)
        self.assertIn("Junior Frontend Engineer", self.why("http://["))
        self.assertIn("Nothing is known", self.nothing("http://[1"))

    def test_only_a_web_link_goes_into_a_command(self) -> None:
        self.run_of(self.advert(url="--draft", title="Junior Frontend Engineer"))
        self.assertNotIn(" add ", self.why("Jura"))

    def test_no_control_character_of_a_stranger_reaches_the_terminal(self) -> None:
        bad = "\x1b[2J\x07\x9b"
        for n in (1, 9):  # told in full, then a line for each
            with self.subTest(n):
                self.run_of(*(self.advert(n=i, co=f"Jura{bad}", title=f"Junior{bad} Dev {i}") for i in range(n)))
                self.judged(self.advert(n=99, co=f"Jura{bad}", title=bad), reason=bad, company_name=f"Jura{bad}")
                self.assertNotRegex(self.why("Jura"), r"[\x00-\x1f\x7f-\x9f]")
        in_name = "" if os.name == "nt" else bad  # Windows takes none in the name of a folder
        self.role(f"Kelp{in_name}, Engineer", folder="Archive", dealbreaker=f"Too far{bad}")
        self.assertNotRegex(self.why("Kelp"), r"[\x00-\x1f\x7f-\x9f]")
        self.assertNotRegex(self.nothing(f"Nobody{bad}"), r"[\x00-\x09\x0b-\x1f\x7f-\x9f]")

    def test_words_with_no_letter_are_a_mistake_of_the_command_line(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["rolecrawl why", "!!"]),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as stop,
        ):
            why.main()
        self.assertEqual(stop.exception.code, 2)


class NeverSeen(Fixture):
    """An advert that no file knows."""

    def test_it_says_where_it_looked_and_how_to_have_the_company_read(self) -> None:
        self.run_of(self.advert(co="Kelp"), day="2026-12-20")
        said = self.nothing("Jura")
        self.assertIn("your tracker, the bin, the AI's verdicts or the adverts since 20 December.", said)
        self.assertIn("keep_run_files_days", said)
        self.assertIn("No job board of that name is on the lists that a run reads.", said)
        self.assertIn("watchlist", said)

    def board(self, asked: str, *boards: dict[str, str], health: dict[str, Any] | None = None) -> str:
        """What is said of a company whose job boards are the only ones on the lists."""
        with (
            mock.patch.object(job_boards, "load_companies", return_value=list(boards)),
            mock.patch.object(
                saved_files, "load_state", side_effect=lambda name, _: (health or {}) if "health" in name else []
            ),
        ):
            return self.nothing(asked)

    def test_a_company_whose_job_board_is_read_is_said_to_be(self) -> None:
        for asked, board in (
            ("Hopper", {"ats": "ashby", "slug": "hopper"}),
            ("Hopper frontend", {"ats": "ashby", "slug": "hopper"}),
            ("Bosch", {"ats": "smartrecruiters", "slug": "boschgroup"}),
            ("NVIDIA", {"ats": "workday", "slug": "nvidia/wd5/ExternalSite"}),
            (
                "Société Générale",
                {"ats": "careers", "slug": "https://careers.example/jobs", "name": "Societe Generale"},
            ),
        ):
            with self.subTest(asked):
                said = self.board(asked, board)
                self.assertIn("Every run reads the job board ", said)
                self.assertIn(board["slug"], said)
                only_titles = "only those with a title like yours (job_titles)"
                self.assertEqual(only_titles in said, board["ats"] in ("workday", "smartrecruiters"))
                self.assertTrue(said.endswith("add <link>"), said)
        self.assertIn("No job board of that name", self.board("Hop on", {"ats": "ashby", "slug": "hopper"}))

    def test_a_company_whose_job_board_no_run_can_read_is_said_to_be(self) -> None:
        said = self.board("Bolt", {"ats": "ashbyy", "slug": "bolt"})
        self.assertIn(f"No run can read ashbyy/bolt in {ui.short(saved_files.saved('companies.json'))}.", said)
        self.assertNotIn("Every run reads", said)
        self.assertTrue(said.endswith("add <link>"), said)
        both = self.board("Bolt", {"ats": "ashbyy", "slug": "bolt"}, {"ats": "ashby", "slug": "bolt"})
        self.assertIn("Every run reads the job board ashby/bolt.", both)

    def test_a_company_on_your_watchlist_is_known_by_the_name_you_gave_it(self) -> None:
        for link in ("https://jobs.ashbyhq.com/xyz", "https://xyz.example/careers"):
            with self.subTest(link):
                self.cfg = self.cfg | {"watchlist": [{"name": "Jura Labs", "careers_url": link}]}
                self.assertIn("xyz", self.nothing("Jura"))

    def test_what_a_job_board_gave_is_said_only_when_it_answered(self) -> None:
        self.run_of(self.advert(co="Kelp"))
        of = {"ats": "ashby", "slug": "hopper"}
        down = self.board("Hopper", of, health={"ashby:hopper": {"ok": False, "count": 0}})
        self.assertIn("In the last run, it did not answer.", down)
        no = {"ok": False, "count": 0, "why": web.Refusal.REFUSED}
        self.assertIn("In the last run, it refused to answer.", self.board("Hopper", of, health={"ashby:hopper": no}))
        read = self.board("Hopper web", of, health={"ashby:hopper": {"ok": True, "count": 12}})
        self.assertIn("The last run took 12 adverts from it, and none fits.", read)
        (self.listings / f"{TODAY}_listings.json").unlink()
        self.assertNotIn("none fits", self.board("Hopper web", of, health={"ashby:hopper": {"ok": True, "count": 12}}))

    def test_a_link_on_a_site_that_is_never_read_gets_no_command_that_would_fail(self) -> None:
        link = "https://www.linkedin.com/jobs/view/12345678"
        said = self.nothing(link)
        self.assertIn("rolecrawl never reads that site.", said)
        self.assertIn("its link on the employer's own site", said)
        self.assertNotIn(f"add {link}", said)
        self.assertNotIn("the bin", said)  # it is not looked in for a link
        self.run_of(self.advert(url=link))
        self.assertNotIn(" add http", self.why(link))

    def test_a_link_comes_with_the_command_that_adds_it(self) -> None:
        said = self.nothing("https://jobs.example.com/jura/7?a=1&b=2")
        self.assertIn("none are saved now", said)
        self.assertTrue(said.endswith('add "https://jobs.example.com/jura/7?a=1&b=2"'), said)

    def test_a_damaged_file_stops_nothing_and_is_left_as_it_is(self) -> None:
        damaged = [self.listings / f"{TODAY}_listings.json", self.reviews / f"{TODAY}_reviewed.json"]
        for path in damaged:
            path.write_text("[{", encoding="utf-8")
        self.assertIn("Nothing is known", self.nothing("Jura"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in damaged], ["[{", "[{"])


class ItOnlyLooks(Fixture):
    """`why` asks no network and no AI, and changes no file."""

    def test_a_question_writes_nothing_and_asks_nobody(self) -> None:
        self.role()
        self.judged(self.advert(co="Kelp", n=3))
        self.run_of(self.advert(co="Kelp", n=2))
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}
        with (
            mock.patch.object(web, "get", side_effect=AssertionError("the network")),
            mock.patch.object(saved_files, "update_state", side_effect=AssertionError("a state file")),
        ):
            self.why("Kelp")
            self.nothing("Nobody")
        self.assertEqual(
            {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.root.rglob("*") if p.is_file()}, before
        )

    def test_a_question_leaves_a_note_cut_short_to_the_next_command_and_stops_for_init(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["rolecrawl"]),
            mock.patch.dict(os.environ),
            mock.patch.object(unfinished_notes, "finish_writes") as finish,
            self.assertRaises(SystemExit) as stop,
        ):
            cli.run("why", "why", "main", ["Nobody"])
        finish.assert_not_called()
        self.assertIn("Nothing is known", str(stop.exception.code))
        with mock.patch.object(rename, "pending_now", return_value=True), self.assertRaises(SystemExit) as stop:
            cli.run("why", "why", "main", ["Nobody"])
        self.assertIn("init", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
