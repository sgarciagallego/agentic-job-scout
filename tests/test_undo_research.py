"""Tests for undo.py: a company that is researched again, once its card is back in To add."""

from __future__ import annotations

import contextlib
import io
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    draft,
    evidence_file,
    files,
    headings,
    index_note,
    layout,
    llm,
    names,
    one_advert,
    pace,
    research,
    restore,
    roles,
    saved_files,
    undo,
    watch,
)

from .support import (
    DRAFTED,
    LINK,
    MINUTE,
    NEW,
    ROLE,
    WANTED,
    Board,
    ended,
    in_the_container,
    made_up_ai,
    one_day,
    posting,
)

BOLT = '"https://jobs.example.com/bolt/9"'  # another role's, as its note has it


class ResearchedAgain(Board):
    def test_a_reason_that_an_earlier_rolecrawl_kept_has_no_short_form_and_is_told_as_it_is(self) -> None:
        index = self.role("Adding", documents=False)
        kept = {"stays": "The AI's research failed.", "in_full": "The AI's research failed."}
        ended = undo._filed(self.cfg, index.parent, index, kept)
        self.assertEqual((ended.how, names.short(ended.why)), (undo.KEPT, "The AI's research failed."))

    def test_an_advert_that_is_gone_or_cannot_be_read_keeps_the_old_research_and_says_why(self) -> None:
        gone, unread = "its advert may have closed.", "its advert's page could not be read."
        for outcome, said, told in (
            (one_advert.Outcome.NO_POSTING, "no advert on it matched the link", gone),
            (one_advert.Outcome.NO_ANSWER, "gave no answer, or an error", gone),
            (one_advert.Outcome.NEVER_READ, "its terms ban automated reading", unread),
            (
                one_advert.Outcome.UNREACHED,
                "could not be reached. Check your internet connection and the link. Move the card into To add to try again.",
                unread,
            ),
        ):
            with self.subTest(outcome):
                self.alert.reset_mock()
                self.web.return_value = one_advert.Advert(outcome)
                index = self.role("Shortlisted", f"Acme, {outcome}", documents=False)
                before = self.note(index, roles.COMPANY)
                self.moved_back(index, "To add")
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.note(index, roles.COMPANY), before)
                self.assertIn(WANTED, self.note(index, self.prepared))
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertIn("the research from before stays", self.log_of(index))
                self.assertIn(said, self.log_of(index))
                self.alert.assert_called_once()
                self.assertEqual(
                    self.alert.call_args.args[2], f"{index.parent.name}: {told} The earlier research stays."
                )
        self.claude.assert_not_called()

    def test_an_advert_whose_site_rests_says_until_when_and_not_that_it_may_have_closed(self) -> None:
        def turned_away(*_: Any, **__: Any) -> one_advert.Advert:
            pace.note_refused_by("acme.example")
            return one_advert.Advert(one_advert.Outcome.NO_ANSWER)

        self.web.side_effect = turned_away
        until = datetime(2026, 12, 26, 18, 45).timestamp()
        index = self.role("Shortlisted", documents=False)
        with mock.patch.object(pace, "rests_until", lambda hosts: until if hosts == {"acme.example"} else 0.0):
            pace.note_refused_by("bolt.example")  # by an advert before this one
            _, why = undo._advert(index.parent, files.note_text(index))
            self.moved_back(index, "To add")
        said = "site asked rolecrawl to wait until 18:45 on 26 December. Then move the card into To add to try again."
        self.assertEqual(why, f"This {said}")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(f"the research from before stays. This {said}", self.log_of(index))
        self.assertEqual(self.alert.call_args.args[2], f"{index.parent.name}: its {said}")

    def test_the_employer_s_own_page_is_read_where_the_note_has_one(self) -> None:
        index = self.role("Shortlisted", documents=False)
        page = "https://acme.example/jobs/1"
        text = index.read_text(encoding="utf-8")
        now = (
            text.replace("## My notes", f"- **Employer's own page:** [acme]({page}).\n\n## My notes")
            if self.EARLIER
            else text.replace("|Advert]]", f"|Advert]] · [Employer's own page](<{page}>)")
        )
        self.assertIn(page, now)
        files.write_text(index, now)
        self.dated(index, -600)
        self.moved_back(index, "To add")
        self.assertEqual(self.web.call_args.args[0], page)
        self.assertEqual(self.claude.call_args.args[2], LINK)

    def test_an_advert_you_pasted_is_taken_from_the_ad_note_and_its_text_is_not_sent(self) -> None:
        index = self.role("Shortlisted", documents=False)
        ad = index.parent / "Ad.md"
        files.write_text(ad, ad.read_text(encoding="utf-8").replace('"ashby"', '"pasted"'))
        before = ad.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        self.web.assert_not_called()
        self.assertEqual(self.claude.call_args.args[3], "")  # it can hold a message that names you
        self.assertEqual(ad.read_text(encoding="utf-8"), before)
        self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_an_advert_whose_words_changed_replaces_the_ad_note_and_the_old_text_goes_with_the_research(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Shortlisted", documents=False)
        ad = self.note(index, roles.AD)
        self.moved_back(index, "To add")
        self.assertIn("maps for schools", self.note(index, roles.AD))
        self.assertNotIn("hospitals", self.note(index, roles.AD))
        self.assertIn('source: "ashby"', self.note(index, roles.AD))
        self.assertEqual(self.binned_text("Research", "Ad.md"), ad)
        self.assertIn("The advert's text has changed", self.log_of(index))

    def test_an_advert_that_is_read_again_keeps_its_headings_and_lists(self) -> None:
        self.web.return_value = posting("The work\nWe build maps for schools now.", shape="#-")
        index = self.role("Shortlisted", documents=False)
        self.moved_back(index, "To add")
        self.assertIn("\n## The work\n- We build maps for schools now.\n", self.note(index, roles.AD))

    def test_an_ad_note_you_wrote_in_stays_and_the_log_says_that_the_advert_changed(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Shortlisted", documents=False)
        ad = index.parent / "Ad.md"
        files.write_text(ad, ad.read_text(encoding="utf-8") + "\nAsk about the night shifts.\n")
        before = ad.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        self.assertEqual(ad.read_text(encoding="utf-8"), before)
        self.assertIn("The Ad note keeps the text from before", self.log_of(index))

    def test_the_advert_you_applied_to_stays_in_the_ad_note_when_its_words_have_changed(self) -> None:
        self.web.return_value = posting("We build maps for schools now.")
        index = self.role("Applied")
        before = self.note(index, roles.AD)
        self.moved_back(index, "To add")
        self.assertEqual(self.note(index, roles.AD), before)
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Ad.md", self.in_bin()["Research"])
        self.assertIn("from before, as it is the one you may have applied to.", self.log_of(index))

    def test_what_you_typed_in_the_research_stays_in_the_note_and_no_draft_aims_at_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        for name, was, now in (
            (roles.COMPANY, "Deep Culture.", "Deep Culture.\n\nMy cousin works there."),
            (self.prepared, WANTED, WANTED.replace("Three years", "Five years, I counted")),
        ):
            path = index.parent / f"{name}.md"
            files.write_text(
                path, path.read_text(encoding="utf-8").replace(was, now) + "\n## Mine\n\nCall them Monday.\n"
            )
        self.moved_back(index, "To add")
        company = roles.sections(self.note(index, roles.COMPANY))[1]
        self.assertIn("My cousin works there.", company[roles.EARLIER])
        if self.EARLIER:
            self.assertNotIn("Culture", company)  # the new research has nothing for it
        else:
            self.assertEqual(company[layout.WORKING], "Not found.")
        kept = roles.sections(self.note(index, self.prepared))[1]
        self.assertIn("Five years, I counted", kept[roles.EARLIER])
        self.assertEqual(self.wants(index), [])
        for name in (roles.COMPANY, self.prepared):
            self.assertIn("Call them Monday.", self.note(index, name))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertNotIn(f"Prepared {roles.QUESTIONS}.", self.note(index, self.prepared))

    def test_research_from_before_this_version_stays_in_the_notes_as_nothing_shows_who_wrote_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        saved_files.saved(cards.CARDS).unlink()
        self.moved_back(index, "To add")
        self.assertEqual(self.in_bin(), {})
        self.assertIn("Deep Mission", roles.sections(self.note(index, roles.COMPANY))[1][roles.EARLIER])
        self.assertIn(WANTED, roles.sections(self.note(index, self.prepared))[1][roles.EARLIER])
        self.assertEqual(self.wants(index), [])
        self.assertIn('under "Earlier research"', self.log_of(index))

    def test_the_ratings_and_the_pay_stay_and_the_log_says_where_the_new_research_differs(self) -> None:
        self.claude.return_value = NEW | {"values_fit": "Low", "open_to_home": "No"}
        index = self.role("Shortlisted", documents=False)
        before = index.read_text(encoding="utf-8")
        self.moved_back(index, "To add")
        after = index.read_text(encoding="utf-8")
        for key in ("skills", "values", "pay_min", "pay_max", "confidence"):
            self.assertEqual(
                index_note.Role(index, False, after).get(key), index_note.Role(index, False, before).get(key)
            )
        self.assertIn("It rates their values Low, and `values` in this role's Index is Medium.", self.log_of(index))
        self.assertIn("closed to someone living in", self.log_of(index))

    def test_while_claude_is_out_of_reach_the_card_waits_in_to_add(self) -> None:
        for error, pause in (
            (llm.UnavailableError("Claude Code is not signed in."), watch.PAUSE),
            (llm.CallLimitError(3), 24 * 3600),
        ):
            with self.subTest(type(error).__name__):
                index = self.role("Shortlisted", f"Acme, {pause}", documents=False)
                self.claude.side_effect = error
                with (
                    self.assertLogs("watch", "WARNING"),
                    mock.patch.object(watch, "calls_resume_at", return_value=None),
                ):
                    self.moved_back(index, "To add")
                    self.assertEqual(self.status(index), "To add")
                    self.assertIn(WANTED, self.note(index, self.prepared))
                    self.assertEqual(self.in_bin(index.parent.name), {})
                    calls = self.claude.call_count
                    self.wait(120)
                    self.assertEqual(self.claude.call_count, calls)
                    self.claude.side_effect = None
                    self.watcher = self.start()  # a wait of hours sees the watcher start again
                    self.now += pause
                    self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_a_stop_after_claude_answered_goes_on_from_the_answer_and_does_nothing_twice(self) -> None:
        for where, step in ((binned, "put"), (research, "write_if_changed"), (cards, "wrote"), (cards, "ended")):
            with self.subTest(step):
                self.claude.reset_mock()
                index = self.role("Shortlisted", f"Acme, {step}", documents=False)
                with mock.patch.object(where, step, side_effect=KeyboardInterrupt), self.assertLogs("watch"):
                    self.moved_back(index, "To add")  # the pool's thread ends as a stop would end it
                self.watcher = self.start()
                self.wait(20)
                self.claude.assert_called_once()
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
                self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})
                self.assertEqual(self.log_of(index).count("researched again"), 1)
                self.assertEqual(cards.again(index.parent.name), (False, None))

    def test_new_research_that_a_note_cannot_take_is_kept_and_tried_again_and_holds_up_no_other_move(self) -> None:
        index = self.role("Shortlisted", documents=False)
        held = mock.patch.object(research, "write_if_changed", side_effect=PermissionError(13, "used by another"))
        with held, self.assertLogs("watch", "WARNING") as logs:
            self.moved_back(index, "To add")
            self.wait(MINUTE * 3)
            self.assertEqual(self.status(index), "Adding")
            self.drag(index, "Not applying")
            self.wait(10)
        self.assertEqual(len(logs.output), 1)
        self.wait(MINUTE)
        self.claude.assert_called_once()
        self.assertFalse(index.exists())  # archived, as you asked meanwhile
        restore.restore(self.cfg, ROLE)
        self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertEqual(self.in_bin(), {"Research": self.researched})

    def away(self) -> Path:
        """The vault goes away, as a disk that is taken out does. Returns where it is meanwhile."""
        out = self.root / "Roles, on a disk that is out"
        self.cfg["roles_dir"].rename(out)
        return out

    def assert_new_research_came(self, index: Path) -> None:
        """It is in the notes, and was paid for once."""
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})
        self.assertEqual(self.log_of(index).count("the company was"), 1)
        self.assertEqual(cards.again(index.parent.name), (False, None))

    def test_a_vault_that_goes_away_while_claude_is_asked_costs_no_second_call(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def answer(*_: Any) -> dict[str, str]:
            out.append(self.away())
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.watcher = self.start()  # and rolecrawl is started again meanwhile
        self.wait(MINUTE)
        out[0].rename(self.cfg["roles_dir"])
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_one_that_goes_away_once_the_notes_have_it_costs_none_either(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []
        wrote = cards.wrote

        def gone(role: str, sections: dict[str, str]) -> None:
            wrote(role, sections)
            out.append(self.away())

        self.wait(6)
        self.drag(index, "To add")
        with mock.patch.object(cards, "wrote", side_effect=gone):
            self.wait(MINUTE + 10)
        out[0].rename(self.cfg["roles_dir"])
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_research_that_fails_while_the_vault_is_away_is_not_paid_for_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def answer(*_: Any) -> dict[str, str]:
            out.append(self.away())
            raise TypeError("research came back without its JSON")

        self.claude.side_effect = answer
        with self.assertLogs("watch"):
            self.moved_back(index, "To add")
            out[0].rename(self.cfg["roles_dir"])
            self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("The AI's research failed", self.log_of(index))
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        self.alert.assert_called_once()

    def rename(self, index: Path) -> Path:
        """You give the role's folder another name in Obsidian, which changes the links to it."""
        new = index.parent.with_name("Acme, the good one") / index.name
        index.parent.rename(new.parent)
        files.write_text(new, new.read_text(encoding="utf-8").replace(f"/{ROLE}/", f"/{new.parent.name}/"))
        self.dated(new, 0)
        return new

    def rename_while_claude_is_asked(self, index: Path, a_new_day: bool) -> Path:
        """You rename the role's folder before Claude has answered, and midnight passes then or not."""
        new = []

        def answer(*_: Any) -> dict[str, str]:
            new.append(self.rename(index))
            for _look in range(2):  # it is there before Claude has answered
                if a_new_day:
                    self.watcher.pruned = None
                self.assertTrue(self.watcher.look())
                self.now += 10
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        return new[0]

    def test_a_folder_you_rename_while_claude_is_asked_gets_the_new_research(self) -> None:
        index = self.role("Shortlisted", documents=False)
        new = self.rename_while_claude_is_asked(index, a_new_day=False)
        self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        self.assert_new_research_came(new)

    def test_so_does_one_you_rename_while_a_new_day_begins(self) -> None:
        index = self.role("Shortlisted", documents=False)
        new = self.rename_while_claude_is_asked(index, a_new_day=True)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(new)

    def test_what_is_known_of_a_role_you_deleted_goes_the_next_day_and_of_no_other(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        passed_on = self.role("Shortlisted", "Passed on", documents=False)
        index = self.role("Shortlisted", documents=False)
        with one_day(watch):
            self.wait(6)
            (self.root / "Archive").mkdir()
            passed_on.parent.rename(self.root / "Archive" / "Passed on")
            shutil.rmtree(index.parent)
            self.wait(6)
            self.assertIsNotNone(cards.known(ROLE))
        self.watcher.pruned = None  # a day later
        self.look()
        self.assertIsNone(cards.known(ROLE))
        for name in ("Another", "Passed on"):
            self.assertIsNotNone(cards.known(name))

    def test_what_is_known_of_its_research_goes_with_a_role_you_rename_as_a_new_day_begins(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        new = self.rename(index)
        self.watcher.pruned = None  # its note is not still yet, so the look cannot tell which role this is
        self.wait(6)
        self.moved_back(new, "To add")
        self.assert_new_research_came(new)

    def test_so_does_it_when_a_draft_under_its_old_name_ends_then(self) -> None:
        index = self.role("Drafting", documents=False)
        self.wait(6)
        ends = threading.Event()
        self.addCleanup(ends.set)
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(ended(ends))
        new = self.rename(index)
        self.now += 10
        for what in ("it goes on", "it has ended", "you have moved the card"):
            if what == "it has ended":
                ends.set()
                self.watcher.drafting[ROLE].result()
            elif what == "you have moved the card":
                self.drag(new, "Shortlisted")
            self.watcher.pruned = None
            self.assertTrue(self.watcher.look())
        self.assertEqual(self.watcher.drafting, {})
        self.moved_back(new, "To add")
        self.assert_new_research_came(new)

    def test_a_role_whose_folder_is_away_during_its_draft_is_still_known(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        index = self.role("Drafting", documents=False)
        self.wait(6)
        ends = threading.Event()
        self.addCleanup(ends.set)
        self.watcher.drafting[ROLE] = self.watcher.pool.submit(ended(ends))
        index.parent.rename(self.root / "being synced")
        self.watcher.pruned = None
        self.assertTrue(self.watcher.look())
        self.assertIsNotNone(cards.known(ROLE))

    def test_an_answer_stays_while_the_folder_is_away_and_goes_with_its_new_name(self) -> None:
        self.role("Shortlisted", "Another", documents=False)  # or the whole vault would seem to be away
        index = self.role("Shortlisted", documents=False)
        away = self.root / "being synced"

        def answer(*_: Any) -> dict[str, str]:
            index.parent.rename(away)  # a sync tool removes the old folder first, and brings the new one later
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        for _ in range(3):
            self.watcher.pruned = None  # each on a later day
            self.now += 24 * 3600
            self.look()
        new = index.parent.with_name("Acme, the good one") / index.name
        away.rename(new.parent)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(new)

    def test_a_card_that_never_becomes_known_puts_the_forgetting_off_for_an_hour_at_most(self) -> None:
        self.role("Shortlisted", "Another", documents=False)
        typed_wrong = self.role("Shortlisted", "Mistyped", documents=False, advert=BOLT)
        files.write_text(typed_wrong, re.sub(r"(?m)^status:.*$", "status: Shortlised", self.note(typed_wrong, "Index")))
        self.dated(typed_wrong, -600)
        cards.forget_all_but({"Another"})  # as for a note that came with this status from another device
        for day in (1, 2):
            index = self.role("Shortlisted", documents=False)
            with self.subTest(day=day), one_day(watch):
                self.watcher.pruned = None
                self.wait(6)
                shutil.rmtree(index.parent)
                for minutes, there in ((30, True), (31, False)):
                    self.now += minutes * 60
                    self.look()
                    self.assertIs(cards.known(ROLE) is not None, there)
        self.assertIsNone(cards.known("Mistyped"))

    def deleted_and_its_name_given_to_another(self, index: Path, advert: str) -> None:
        """You delete a role, and give the folder of another one its name."""
        shutil.rmtree(index.parent)
        other = self.role("Shortlisted", "Bolt, Designer", documents=False, advert=advert, company='"Bolt"')
        self.wait(6)
        other.parent.rename(index.parent)

    def notes_of(self, index: Path) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(index.parent.glob("*.md"))}

    def test_an_answer_is_never_written_to_another_role_that_you_give_the_name(self) -> None:
        for link in (BOLT, '""'):
            for off in (False, True):
                with self.subTest(link=link, off=off):
                    index = self.role("Shortlisted", documents=False)
                    if link == '""':  # neither has a link, as when you gave the adverts' text yourself
                        text = re.sub(r"(?m)^advert:.*$", 'advert: ""', index.read_text(encoding="utf-8"))
                        files.write_text(index, text)
                        ad = index.parent / "Ad.md"
                        files.write_text(ad, ad.read_text(encoding="utf-8").replace('"ashby"', '"pasted"'))
                        self.dated(index, -600)
                    with self.held_notes():
                        self.moved_back(index, "To add")
                    self.assertIsNotNone(cards.again(ROLE)[1])
                    self.deleted_and_its_name_given_to_another(index, link)
                    before = self.notes_of(index)
                    if off:  # it was renamed while no watcher ran
                        self.watcher = self.start()
                    self.wait(MINUTE * 5)
                    self.assertEqual(self.notes_of(index), before)
                    self.assertEqual(cards.again(ROLE), (False, None))
                    self.assertTrue(
                        cards.is_ours(ROLE, self.culture, "Deep Culture.")
                    )  # and it is known by its own past
                    self.assertIsNone(cards.known("Bolt, Designer"))
                    shutil.rmtree(index.parent)
                    saved_files.saved(cards.CARDS).unlink()

    def test_nor_to_one_you_give_the_name_while_claude_is_asked(self) -> None:
        for company, ads in (("Bolt", True), ("Acme", True), ("Acme", False)):  # another job of one title there too
            with self.subTest(company, ads=ads):
                index = self.role("Shortlisted", documents=False)
                if not ads:
                    (index.parent / "Ad.md").unlink()
                before: list[dict[str, str]] = []

                def answer(
                    *_: Any,
                    index: Path = index,
                    company: str = company,
                    ads: bool = ads,
                    before: list[dict[str, str]] = before,
                ) -> dict[str, str]:
                    shutil.rmtree(index.parent)
                    self.role("Shortlisted", documents=False, advert=BOLT, company=f'"{company}"')
                    ad = index.parent / "Ad.md"
                    files.write_text(ad, self.note(index, "Ad").replace("hospitals", "schools"))
                    if not ads:
                        ad.unlink()
                    before.append(self.notes_of(index))
                    return dict(NEW)

                self.claude.side_effect = answer
                self.moved_back(index, "To add")
                self.wait(MINUTE * 5)
                self.assertEqual(self.notes_of(index), before[0])
                self.assertEqual(cards.again(ROLE), (False, None))
                shutil.rmtree(index.parent)
                saved_files.saved(cards.CARDS).unlink()

    def test_nor_is_a_date_or_a_move_that_waits_done_to_it(self) -> None:
        for was, to in (("Ready to apply", "Shortlisted"), ("Ready to apply", "Applied")):
            with self.subTest(to):
                index = self.role(was)
                self.wait(6)
                self.drag(index, to)
                self.wait(6)
                shutil.rmtree(index.parent)
                self.wait(4)
                other = self.role(to, "Bolt, Designer", advert=BOLT, company='"Bolt"')
                other.parent.rename(index.parent)
                before = self.notes_of(index)
                self.wait(MINUTE * 3)
                self.assertEqual(self.notes_of(index), before)
                self.assertEqual(self.documents(index), DRAFTED)
                shutil.rmtree(index.parent)
                saved_files.saved(cards.CARDS).unlink()

    def before_the_look(self, how: str, index: Path) -> None:
        """What reads or writes a note before the watcher has looked at it as a still one."""
        if how == "a status rolecrawl sets":
            draft.set_status(index, "Ready to apply", only_from="Shortlisted")
        elif how == "a note you are typing in":
            self.dated(index, 0)
        elif how == "init":
            self.assertTrue(headings.is_kept(self.cfg, index, files.note_text(index), index.stat().st_mtime))

    def test_nor_is_an_answer_the_version_before_kept_which_does_not_say_what_it_is_about(self) -> None:
        full = mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device"))
        nothing: contextlib.AbstractContextManager[Any] = contextlib.nullcontext()
        for how in (
            "a status rolecrawl sets",
            "a note you are typing in",
            "init",
            "a full disk",
            "a disk that was full",
        ):
            with self.subTest(how):
                index = self.role("Shortlisted", documents=False)
                self.wait(6)
                with full if how == "a disk that was full" else nothing:  # then it is held in memory
                    cards.answered(ROLE, {"asked": self.now, "research": dict(NEW), "advert": ""})
                self.deleted_and_its_name_given_to_another(index, BOLT)
                self.before_the_look(how, index)
                company = self.note(index, roles.COMPANY)
                with full if how == "a full disk" else nothing:
                    self.wait(MINUTE * 3)
                    self.assertEqual(self.note(index, roles.COMPANY), company)
                self.wait(MINUTE * 3)
                self.assertEqual(self.note(index, roles.COMPANY), company)
                self.assertEqual(cards.again(ROLE), (False, None))
                shutil.rmtree(index.parent)
                saved_files.saved(cards.CARDS).unlink()

    def test_nor_does_its_draft_go_to_the_bin_for_a_move_of_the_older_role(self) -> None:
        for how, known in (("a note you are typing in", True), ("a note you are typing in", False), ("init", True)):
            with self.subTest(how, known=known):
                index = self.role("Ready to apply")
                other = self.role("Shortlisted", "Bolt, Designer", advert=BOLT, company='"Bolt"')
                self.wait(6)
                self.drag(index, "Shortlisted")
                self.wait(6)
                if not known:
                    cards.forget_all_but({ROLE})
                shutil.rmtree(index.parent)
                other.parent.rename(index.parent)
                self.before_the_look(how, index)
                before = self.notes_of(index)
                self.wait(MINUTE * 3)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.notes_of(index), before)
                shutil.rmtree(index.parent)
                saved_files.saved(cards.CARDS).unlink()

    def correct_the_link(self, index: Path, to: str = f"{LINK}?from=you") -> None:
        text = re.sub(r"(?m)^advert:.*$", f"advert: {to}", self.note(index, "Index"))
        files.write_text(index, text)
        self.dated(index, 0)

    def test_a_link_you_correct_while_claude_is_asked_or_its_answer_waits_loses_no_answer(self) -> None:
        for when in ("asked", "waits"):
            with self.subTest(when):
                self.claude.reset_mock()
                index = self.role("Shortlisted", documents=False)

                def answer(*_: Any, when: str = when, index: Path = index) -> dict[str, str]:
                    if when == "asked":
                        self.correct_the_link(index)
                        for _look in range(3):
                            self.now += 2
                            self.assertTrue(self.watcher.look())
                    return dict(NEW)

                self.claude.side_effect = answer
                with self.held_notes() if when == "waits" else contextlib.nullcontext():
                    self.moved_back(index, "To add")
                    if when == "waits":
                        self.correct_the_link(index)
                        self.wait(10)
                self.wait(MINUTE * 3)
                self.assert_new_research_came(index)
                self.assertNotIn("not certain", self.log_of(index))
                shutil.rmtree(index.parent)
                shutil.rmtree(self.root / ".bin")
                saved_files.saved(cards.CARDS).unlink()

    def test_a_card_dragged_a_moment_after_you_paste_or_correct_its_link_is_still_your_move(self) -> None:
        for was in ('""', LINK):
            with self.subTest(was):
                self.claude.reset_mock()
                index = self.role("Shortlisted", documents=False, advert=was)
                self.wait(6)
                self.correct_the_link(index)
                self.now += 2
                self.look()
                self.drag(index, "To add")
                self.wait(MINUTE + 10)
                self.assert_new_research_came(index)
                shutil.rmtree(index.parent)
                shutil.rmtree(self.root / ".bin")
                saved_files.saved(cards.CARDS).unlink()

    def test_a_role_that_gets_a_deleted_ones_name_brings_what_is_known_of_it_however_new_its_note_is(self) -> None:
        index = self.role("Shortlisted", documents=False)  # with nothing that waits
        self.wait(6)
        self.deleted_and_its_name_given_to_another(index, BOLT)
        self.dated(index, 0)  # Obsidian has just put the links in it right
        self.wait(6)
        self.assertIsNone(cards.known("Bolt, Designer"))

    def test_a_link_you_correct_loses_no_more_than_what_waited(self) -> None:
        index = self.role("Applied", documents=False)
        self.wait(6)
        files.write_text(index, self.note(index, "Index").replace(LINK, f"{LINK}?from=you"))
        self.dated(index, 0)
        self.wait(6)
        self.assertTrue(cards.is_ours(ROLE, self.culture, "Deep Culture."))
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.status, known.link), ("Applied", f"{LINK}?from=you"))
        self.drag(index, "Shortlisted")
        self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        self.assertTrue(known.undated)  # it was in Applied, so an employer may have its documents
        files.write_text(index, self.note(index, "Index").replace("?from=you", ""))
        self.dated(index, 0)
        with mock.patch.object(binned, "was_sent", return_value=False):  # even with its mark gone
            self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.link, known.undated), (LINK, True))

    def test_one_you_move_to_archive_by_hand_gets_it_once_it_is_back(self) -> None:
        index = self.role("Shortlisted", documents=False)
        archived = self.root / "Archive" / ROLE

        def answer(*_: Any) -> dict[str, str]:
            archived.parent.mkdir()
            index.parent.rename(archived)
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.watcher.pruned = None  # a day later
        self.wait(10)
        archived.rename(index.parent)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_an_answer_that_cannot_be_saved_is_held_until_the_notes_have_it(self) -> None:
        index = self.role("Shortlisted", documents=False)
        full = OSError(28, "No space left on device")
        refused = [mock.patch.object(saved_files, "update_state", side_effect=full)]
        refused.append(mock.patch.object(binned, "put", side_effect=binned.BinError(binned.DISK_FULL)))

        def answer(*_: Any) -> dict[str, str]:
            for patch in refused:
                patch.start()
                self.addCleanup(patch.stop)
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        self.wait(MINUTE * 2)
        self.assertEqual(self.status(index), "Adding")
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        for patch in refused:
            patch.stop()
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_new_research_is_written_once_when_that_it_was_cannot_be_saved(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        saved, full = (
            cards.wrote,
            mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left")),
        )

        def wrote(role: str, sections: dict[str, str]) -> None:
            saved(role, sections)
            full.start()

        with mock.patch.object(cards, "wrote", side_effect=wrote):
            self.wait(MINUTE + 10)
        text = index.read_text(encoding="utf-8")
        self.wait(MINUTE)
        full.stop()
        self.wait(MINUTE)
        self.watcher = self.start()
        self.wait(MINUTE)
        self.assert_new_research_came(index)
        self.assertEqual(index.read_text(encoding="utf-8"), text)

    def test_a_note_in_another_encoding_stops_it_before_claude_is_asked(self) -> None:
        for name in (roles.COMPANY, roles.APPLICATION, roles.AD):
            with self.subTest(name):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {name}", documents=False)
                note = index.parent / f"{name}.md"
                note.write_bytes(note.read_bytes() + "caf\xe9".encode("latin-1"))
                self.moved_back(index, "To add")
                self.claude.assert_not_called()
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.alert.assert_called_once()
                self.assertIn(f"{name}.md", self.alert.call_args.args[2])
                if name != roles.APPLICATION:  # which has the Log
                    self.assertIn(f"{name}.md", self.log_of(index))

    def test_a_note_that_becomes_unreadable_during_it_costs_no_second_call(self) -> None:
        index = self.role("Shortlisted", documents=False)
        note = index.parent / "Company.md"
        before = note.read_bytes()

        def answer(*_: Any) -> dict[str, str]:
            note.write_bytes(before + "caf\xe9".encode("latin-1"))
            return dict(NEW)

        self.claude.side_effect = answer
        self.moved_back(index, "To add")
        note.write_bytes(before)
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def held_notes(self) -> contextlib.AbstractContextManager[Any]:
        """Another program has the Company note open, as only Windows minds."""
        write = research.write_if_changed

        def refuse(path: Path, text: str, *was: Any) -> None:
            if path.name == "Company.md":
                raise PermissionError(13, "used by another process")
            write(path, text, *was)

        return mock.patch.object(research, "write_if_changed", side_effect=refuse)

    def test_a_card_moved_to_to_draft_waits_for_new_research_that_its_notes_cannot_take(self) -> None:
        index = self.role("Shortlisted", documents=False)
        aims: list[list[Any]] = []

        def generate(*_: Any) -> draft.Outcome:
            aims.append(draft.top_wants(self.note(index)))
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            with self.held_notes(), self.assertLogs("watch", "WARNING"):
                self.moved_back(index, "To add")
                self.drag(index, "To draft")
                self.wait(MINUTE * 4)
                self.assertEqual(aims, [])
                self.assertEqual(self.status(index), "To draft")
                self.assertNotIn("not in its notes yet", self.log_of(index))
                self.wait(MINUTE * 10)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), 1)
            self.wait(MINUTE + 10)
        self.assertEqual(aims, [[]])  # the old table is gone, so the draft prepares the role again
        self.claude.assert_called_once()
        self.assertIn("New mission", self.note(index, roles.COMPANY))

    def test_new_research_that_waits_long_sends_one_alert_whatever_note_is_held(self) -> None:
        write = research.write_if_changed
        for held in ("Company.md", "Application.md"):
            with self.subTest(held):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {held}", documents=False)

                def refuse(path: Path, text: str, *was: Any, name: str = held) -> None:
                    if path.name == name:
                        raise PermissionError(13, "used by another process", str(path))
                    write(path, text, *was)

                refused = mock.patch.object(research, "write_if_changed", side_effect=refuse)
                with refused, self.assertLogs("watch", "WARNING"):
                    self.moved_back(index, "To add")
                    self.wait(watch.SAY_IT_WAITS / 2)
                    self.alert.assert_not_called()
                    self.wait(watch.SAY_IT_WAITS * 3)
                    self.alert.assert_called_once()
                    title, message = self.alert.call_args.args[1:]
                    self.assertEqual(title, "rolecrawl: new research is waiting")
                    self.assertTrue(message.startswith(f"{index.parent.name}: "), message)
                    self.assertNotIn(str(self.root), message)
                self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.alert.assert_called_once()

    def test_each_long_wait_is_said_in_the_log(self) -> None:
        index = self.role("Shortlisted", documents=False)
        for times in (1, 2):
            with self.held_notes(), self.assertLogs("watch", "WARNING"):
                self.moved_back(index, "To add")
                self.wait(watch.SAY_IT_WAITS / 2)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), times - 1)
                self.wait(watch.SAY_IT_WAITS)
                self.assertEqual(self.log_of(index).count("not in its notes yet"), times)
            self.wait(MINUTE + 10)
            self.assertEqual(self.status(index), "Shortlisted")

    def test_why_it_was_not_researched_is_said_once_while_its_card_cannot_be_moved_on(self) -> None:
        self.web.return_value = one_advert.Advert(one_advert.Outcome.NO_POSTING)
        set_status = draft.set_status
        for error in (PermissionError(13, "used by another process"), TypeError("no reason to be known")):
            with self.subTest(type(error).__name__):
                self.alert.reset_mock()
                index = self.role("Shortlisted", f"Acme, {type(error).__name__}", documents=False)

                def refused(note: Path, new: str, only_from: str, *more: Any, why: Exception = error) -> bool:
                    if new == "Shortlisted":
                        raise why
                    return set_status(note, new, only_from, *more)

                with mock.patch.object(draft, "set_status", side_effect=refused), self.assertLogs("watch"):
                    self.moved_back(index, "To add")
                    self.wait(MINUTE * 4)
                self.assertEqual(self.status(index), "Adding")
                self.wait(MINUTE + 10)
                self.assertEqual(self.status(index), "Shortlisted")
                self.assertEqual(self.log_of(index).count("the company was not researched again"), 1)
                self.alert.assert_called_once()

    def test_a_vault_that_goes_away_while_claude_is_out_of_reach_only_waits(self) -> None:
        index = self.role("Shortlisted", documents=False)
        out: list[Path] = []

        def unreachable(*_: Any) -> None:
            out.append(self.away())
            raise llm.UnavailableError("Claude Code is not signed in.")

        self.claude.side_effect = unreachable
        with self.assertLogs("watch", "WARNING"), mock.patch.object(watch, "calls_resume_at", return_value=None):
            self.moved_back(index, "To add")
            self.claude.side_effect = None
            self.claude.reset_mock()
            out[0].rename(self.cfg["roles_dir"])
            self.wait(watch.PAUSE + MINUTE)
        self.assertNotIn("rolecrawl stopped", self.log_of(index))
        self.assert_new_research_came(index)

    def test_the_draft_command_does_not_use_the_old_research_then_either(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            self.drag(index, "Shortlisted")
            with (
                mock.patch.object(draft, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["draft", ROLE]),
                mock.patch.object(draft, "generate") as generate,
                self.assertRaisesRegex(SystemExit, f"does that, so keep it on: {re.escape(files.program())} watch"),
            ):
                draft.main()
            with in_the_container(), self.assertRaisesRegex(SystemExit, "so keep it on: docker compose up -d"):
                research.stop_if_researched_again(index.parent)
        generate.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_the_research_command_waits_for_it_too_or_the_older_would_replace_the_newer(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def deep() -> None:
            with (
                mock.patch.object(research, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["research", ROLE]),
                mock.patch.object(research, "find_out") as find_out,
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaisesRegex(SystemExit, "is being researched again"),
            ):
                research.main()
            find_out.assert_not_called()

        def answer(*_: Any) -> dict[str, str]:
            deep()
            return dict(NEW)

        self.claude.side_effect = answer
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            deep()
        self.wait(MINUTE + 10)
        self.assert_new_research_came(index)

    def test_a_stop_just_after_the_copies_went_to_the_bin_makes_no_second_ones(self) -> None:
        index = self.role("Shortlisted", documents=False)
        put = binned.put

        def stopped(*args: Any, **kwargs: Any) -> None:
            put(*args, **kwargs)
            raise KeyboardInterrupt

        with mock.patch.object(binned, "put", side_effect=stopped), self.assertLogs("watch"):
            self.moved_back(index, "To add")
        self.watcher = self.start()
        self.wait(MINUTE)
        self.assert_new_research_came(index)
        self.assertEqual(len(list((self.root / ".bin" / ROLE).iterdir())), 1)

    def test_a_new_role_of_the_name_of_an_archived_one_does_not_get_its_research(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with self.held_notes(), self.assertLogs("watch", "WARNING"):
            self.moved_back(index, "To add")
            self.drag(index, "Not applying")
            self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        index = self.role("Shortlisted", documents=False)
        before = self.note(index, roles.COMPANY)
        self.wait(MINUTE)
        self.assertEqual(self.note(index, roles.COMPANY), before)

    def test_with_no_way_to_save_that_claude_is_asked_it_is_not(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with mock.patch.object(cards, "ask", return_value=False):
            self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("could not save that it asks the AI", self.log_of(index))

    def test_a_card_dragged_to_adding_goes_back_to_shortlisted(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.moved_back(index, "Adding")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went_of_the_research(index)

    def assert_nothing_went_of_the_research(self, index: Path) -> None:
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(index.parent.name), {})
        self.claude.assert_not_called()

    def test_a_stop_while_claude_is_asked_ends_it_and_loses_nothing(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        draft.set_status(index, "Adding", only_from="To add")  # a watcher killed during the call leaves this
        cards.ask(ROLE)
        self.watcher = self.start()
        self.wait(20)
        self.assertEqual(self.status(index), "Shortlisted")
        self.claude.assert_not_called()
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertIn("stopped while the AI was at work on it", self.log_of(index))
        self.moved_back(index, "To add")  # you ask for it again
        self.claude.assert_called_once()

    def test_a_stop_before_claude_is_asked_starts_it_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        draft.set_status(index, "Adding", only_from="To add")
        self.watcher = self.start()
        self.wait(20)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_research_that_fails_keeps_the_old_and_says_so_without_quoting_it(self) -> None:
        self.claude.side_effect = TypeError("research came back without its JSON: secret words")
        index = self.role("Shortlisted", documents=False)
        with self.assertLogs("watch", "ERROR"):
            self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(), {})
        self.assertIn("The AI's research failed", self.log_of(index))
        self.assertNotIn("secret words", self.log_of(index) + self.alert.call_args.args[2])

    def test_an_ai_that_does_no_research_on_the_web_ends_it_and_names_the_setting(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with made_up_ai(), mock.patch.dict(self.cfg, {"ai_provider": "robin", "research_model": ""}):
            self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(
            "Robin does no research on the web here. Name an AI that does in research_provider", self.log_of(index)
        )

    def test_a_check_that_stops_it_is_yours_to_mend_and_is_not_called_a_bug(self) -> None:
        self.claude.side_effect = SystemExit("research-light.md has a mistake on line 3")
        index = self.role("Shortlisted", documents=False)
        with self.assertLogs("watch", "ERROR") as logs:
            self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn(undo.CHECK_STOPPED, self.log_of(index))
        self.assertNotIn("bug", self.log_of(index))
        self.assertIn("research-light.md has a mistake on line 3", " ".join(logs.output))
        self.assertEqual([r.getMessage() for r in logs.records if r.exc_info], [])

    def test_a_fault_that_is_tried_again_by_itself_asks_nothing_of_you(self) -> None:
        index = self.role("Shortlisted", documents=False)
        with mock.patch.object(undo, "research_again", side_effect=MemoryError), self.assertLogs("watch", "ERROR"):
            self.moved_back(index, "To add")
            self.wait(watch.SAY_IT_WAITS + MINUTE)
        said = self.log_of(index)
        self.assertIn(f"is not in its notes yet. {undo.NOT_YET} rolecrawl keeps trying", said)
        self.assertNotIn("to try again", said)
        self.assertNotIn("bug", said)

    def test_a_bin_that_cannot_be_written_to_stops_it_before_claude_is_asked(self) -> None:
        index = self.role("Shortlisted", documents=False)
        files.write_text(self.root / ".bin", "a file in the bin's place")
        self.moved_back(index, "To add")
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "Shortlisted")
        self.assertIn("is a link or a file", self.log_of(index))

    def test_a_document_another_program_holds_is_tried_again_and_said_once(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        held = mock.patch.object(binned, "_move", side_effect=PermissionError(13, "used by another process"))
        with held, self.assertLogs("watch", "WARNING") as logs:
            self.wait(MINUTE * 4)
        self.assertEqual(len(logs.output), 1)
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.log_of(index).count("could not be moved to the bin yet"), 1)
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_you_add_and_a_role_researched_again_never_run_at_once(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.wait(6)
        self.drag(index, "To add")
        self.wait(20)
        self.watcher.adding = (self.root / "Roles" / "Bolt.md", mock.Mock(done=lambda: False))
        self.wait(MINUTE * 2)
        self.claude.assert_not_called()
        self.assertEqual(self.status(index), "To add")
        self.watcher.adding = None
        self.wait(10)
        self.claude.assert_called_once()
        self.watcher.again = ROLE, mock.Mock(done=lambda: False)
        card = self.root / "Roles" / "Bolt.md"
        files.write_text(card, f'---\nstatus: "To add"\nadvert: "{LINK}"\n---\n')
        added = watch.AddEnded("moved")
        with (
            mock.patch.object(watch, "add_card", return_value=added) as add_card,
            mock.patch.object(evidence_file, "stop_for_unfilled_evidence"),
        ):
            self.wait(MINUTE)
            add_card.assert_not_called()
            self.watcher.again = None
            self.wait(10)
            add_card.assert_called_once()
