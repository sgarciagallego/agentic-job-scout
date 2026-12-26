"""Tests for undo.py: what a card that is moved back takes away, and what stays."""

from __future__ import annotations

import contextlib
import io
import re
import threading
import unittest
from collections.abc import Callable
from concurrent.futures import wait
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    draft,
    files,
    layout,
    names,
    one_advert,
    restore,
    roles,
    undo,
    vault_files,
    watch,
    website,
    work_marks,
)
from rolecrawl.yaml_text import frontmatter

from .support import CV, DRAFTED, LETTER, LINK, MINUTE, NEW, ROLE, WANTED, Board, ended, posting


class WhatAMoveBackUndoes(Board):
    def test_from_ready_to_apply_or_draft_failed_to_shortlisted_the_draft_goes_to_the_bin(self) -> None:
        for was in ("Ready to apply", "Draft failed"):
            with self.subTest(was):
                index = self.role(was, f"{was}, Engineer")
                own = index.parent / "Portfolio.pdf"
                own.write_bytes(b"yours")
                self.moved_back(index, "Shortlisted")
                self.assertEqual(self.documents(index), [])
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": DRAFTED})
                self.assertTrue(own.exists())
                self.assertEqual(self.status(index), "Shortlisted")
                self.assert_yours_is_there(index)
                self.assertIn(WANTED, self.note(index, self.prepared))  # the research stays
        self.claude.assert_not_called()

    def test_a_card_moved_back_on_a_device_where_status_is_a_list_is_undone_too(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "\n  - Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_status_saved_again_as_a_list_of_one_is_no_move(self) -> None:
        for status in ("Shortlisted", "Ready to apply", "Applied"):
            with self.subTest(status):
                index = self.role(status, f"{status}, Engineer")
                self.wait(6)
                self.drag(index, f"\n  - {status}")
                saved = index.read_text(encoding="utf-8")
                self.wait(MINUTE + 10)
                card = cards.known(index.parent.name)
                assert card is not None
                self.assertEqual((card.status, card.back, card.applied), (status, None, ""))
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
                self.assertEqual(index.read_text(encoding="utf-8"), saved)
        self.claude.assert_not_called()
        self.alert.assert_not_called()

    def test_the_application_note_says_where_the_draft_went_and_no_longer_has_its_links_or_reasons(self) -> None:
        index = self.role("Ready to apply")
        self.assertIn("They map hospitals", roles.sections(self.note(index))[1][self.reason])
        self.moved_back(index, "Shortlisted")
        self.assertRegex(
            self.log_of(index),
            r"- you moved the card back into Shortlisted, so its CV and cover letter are in the bin, "
            r"`Job search/\.bin/Acme, Engineer - UK/\S+ CV and cover letter`\. They go for good after \d+ \w+ \d{4}\.$",
        )
        sections = roles.sections(self.note(index))[1]
        if self.EARLIER:
            self.assertNotIn(roles.DOCUMENTS, sections)
            self.assertEqual(sections[roles.REASONS], f"Prepared {roles.REASONS}.")
            self.assertIn("They map hospitals", sections[roles.EARLIER])  # you may have changed the list, so it is kept
        else:
            self.assertNotIn(CV, sections[roles.DOCUMENTS])
            self.assertEqual((sections[layout.REREAD], sections[layout.REASON]), (layout.NOT_DRAFTED, layout.NO_REASON))
            self.assertNotIn("They map hospitals", self.note(index))  # it is known as rolecrawl's own
        [item] = (self.root / ".bin" / ROLE).iterdir()
        about = (item / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("You moved the card back into Shortlisted.", about)

    def test_from_shortlisted_to_to_add_the_research_goes_to_the_bin_and_is_done_again(self) -> None:
        index = self.role("Shortlisted", documents=False)
        company, prepared = self.note(index, roles.COMPANY), self.note(index, self.prepared)
        self.moved_back(index, "To add")
        self.assertEqual(self.status(index), "Shortlisted")
        self.claude.assert_called_once()
        self.assertEqual(self.claude.call_args.args[:3], ("Acme", "Engineer", LINK))
        self.assertIn("New mission", self.note(index, roles.COMPANY))
        self.assertNotIn("Deep Mission", self.note(index, roles.COMPANY))
        self.assertNotIn(WANTED, self.note(index, self.prepared))
        self.assertEqual(self.in_bin(), {"Research": self.researched})
        self.assertEqual(self.binned_text("Research", "Company.md"), company)  # the whole notes, as they were
        self.assertEqual(self.binned_text("Research", f"{self.prepared}.md"), prepared)
        self.assertRegex(
            self.log_of(index), r"researched again.* Copies of its notes from before are in the bin, `[^`]+ Research`\."
        )
        self.assert_yours_is_there(index)
        self.alert.assert_not_called()

    def test_the_website_it_finds_goes_into_an_empty_property_in_the_same_write_as_the_status(self) -> None:
        for n, (typed, kept) in enumerate({"": "https://www.acme.example", "https://mine.example": ""}.items()):
            with self.subTest(typed):
                index = self.role("Shortlisted", f"Acme {n}, Engineer", documents=False)
                files.write_text(index, website.filled(files.note_text(index), typed))
                self.claude.side_effect = lambda *_: NEW | {"website": "https://www.acme.example/?utm_source=x"}
                with mock.patch.object(vault_files, "write_note", side_effect=vault_files.write_note) as write:
                    self.moved_back(index, "To add")
                writes = [call.args[1] for call in write.call_args_list if call.args[0] == index]
                self.assertEqual([frontmatter(text, "status") for text in writes], ["Adding", "Shortlisted"])
                self.assertEqual(frontmatter(files.note_text(index), "website"), kept or typed)
                self.assertEqual(self.status(index), "Shortlisted")

    def test_from_ready_to_apply_to_to_add_both_go(self) -> None:
        for was in ("Ready to apply", "Draft failed"):
            with self.subTest(was):
                self.claude.reset_mock()
                index = self.role(was, f"{was}, Engineer")
                self.moved_back(index, "To add")
                self.wait(10)
                self.assertEqual(self.documents(index), [])
                self.assertEqual(
                    self.in_bin(index.parent.name),
                    {"CV and cover letter": DRAFTED, "Research": self.researched},
                )
                self.assertEqual(self.status(index), "Shortlisted")
                self.claude.assert_called_once()

    def test_a_status_typed_with_quotes_is_the_same_move_as_a_drag(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, '"Shortlisted"')
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_moved_forward_or_to_a_column_that_undoes_nothing_keeps_everything(self) -> None:
        for was, to in (("Shortlisted", "Ready to apply"), ("Ready to apply", "Applied"), ("Draft failed", "Offer")):
            with self.subTest(f"{was} to {to}"):
                index = self.role(was, f"{was}, {to}")
                self.moved_back(index, to)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})
        self.claude.assert_not_called()

    def test_the_documents_in_documents_dir_go_to_the_bin_there(self) -> None:
        self.cfg["apps_dir"] = self.root.parent / "Applications"
        index = self.role("Ready to apply", documents=False)
        docs = self.cfg["apps_dir"] / ROLE
        docs.mkdir(parents=True)
        for name in DRAFTED:
            files.write_text(docs / name, name)
            self.dated(docs / name, -3600)
        self.moved_back(index, "To add")
        self.wait(10)
        self.assertEqual(list(docs.iterdir()), [])
        found = sorted(p.name[18:] for p in (self.cfg["apps_dir"] / ".bin" / ROLE).iterdir())
        self.assertEqual(found, ["CV and cover letter", "Research"])

    def test_with_its_documents_folder_away_the_log_says_that_none_moved(self) -> None:
        index = self.role("Ready to apply", documents=False)
        self.cfg["apps_dir"] = self.root.parent / "A disk that is not in"
        self.moved_back(index, "Shortlisted")
        self.assertIn("Its CV and cover letter are not in", self.log_of(index))
        self.assertFalse(self.cfg["apps_dir"].exists())


class TheMinute(Board):
    def test_nothing_happens_before_it_is_over(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.wait(6)
                self.drag(index, to)
                self.wait(MINUTE - 4)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.status(index), to)
        self.claude.assert_not_called()

    def test_a_slip_dragged_back_within_it_changes_nothing(self) -> None:
        index = self.role("Ready to apply")
        for slip in ("Shortlisted", "To add"):
            self.wait(6)
            self.drag(index, slip)
            self.wait(20)
            self.drag(index, "Ready to apply")
            self.wait(MINUTE * 2)
        self.assert_nothing_went(index)
        self.assertEqual(self.log_of(index).count("\n"), 1)  # the research and the draft, and no more

    def test_a_card_dragged_a_moment_after_you_typed_in_its_note_is_still_your_move(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Ready to apply", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.now += 1
        self.look()
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_role_that_was_just_added_can_be_moved_back_before_the_first_look(self) -> None:
        index = self.role("Shortlisted", documents=False, deep=False, typed=False)
        self.now += 1
        self.drag(index, "To add")
        self.wait(MINUTE + 10)
        self.claude.assert_called_once()
        self.assertEqual(self.in_bin(), {"Research": ["Company.md"]})

    def test_a_card_moved_on_within_it_does_what_the_last_column_asks(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        self.drag(index, "To add")
        self.wait(MINUTE + 20)
        self.assertEqual(sorted(self.in_bin()), ["CV and cover letter", "Research"])
        other = self.role("Ready to apply", "Bolt, Engineer")
        self.wait(6)
        self.drag(other, "To add")
        self.wait(20)
        self.drag(other, "Shortlisted")
        self.wait(MINUTE + 20)
        self.assertEqual(self.in_bin("Bolt, Engineer"), {"CV and cover letter": DRAFTED})
        self.claude.assert_called_once()  # for the first

    def test_a_note_written_in_during_it_starts_the_minute_again_and_is_kept(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(40)
        self.drag(index, "Shortlisted", lambda t: t.replace("Maps save lives", "I was a nurse"))
        self.wait(40)
        self.assertEqual(self.documents(index), DRAFTED)
        self.wait(30)
        self.assertEqual(self.documents(index), [])
        self.assertIn("I was a nurse", index.read_text(encoding="utf-8"))

    def test_a_card_that_slips_into_adding_goes_back_to_the_column_it_came_from(self) -> None:
        for was in ("Ready to apply", "Draft failed", "Applied", "Shortlisted"):
            with self.subTest(was):
                index = self.role(was, f"Acme, {was}")
                self.moved_back(index, "Adding")
                self.assertEqual(self.status(index), was)
                self.assert_nothing_went(index)
                self.assertIn(f"it is in {was} now", self.log_of(index))

    def test_one_that_goes_on_from_adding_is_moved_back_from_the_column_before_it(self) -> None:
        for to, went in (("Shortlisted", ["CV and cover letter"]), ("To add", ["CV and cover letter", "Research"])):
            with self.subTest(to):
                index = self.role("Ready to apply", f"Acme, {to}")
                self.wait(6)
                self.drag(index, "Adding")
                self.wait(20)
                self.drag(index, to)
                self.wait(MINUTE + 20)
                self.assertEqual(self.documents(index), [])
                self.assertEqual(sorted(self.in_bin(index.parent.name)), went)
                self.assertEqual(self.status(index), "Shortlisted")

    def test_one_that_goes_from_to_add_to_adding_goes_back_to_where_it_was_before_both(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        for slip in ("To add", "Adding"):
            self.drag(index, slip)
            self.wait(20)
        self.wait(MINUTE)
        self.assertEqual(self.status(index), "Ready to apply")
        self.assert_nothing_went(index)

    def test_a_card_moved_to_to_draft_within_it_is_drafted(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        with mock.patch.object(draft, "generate", return_value=draft.Outcome()) as generate:
            self.drag(index, "To draft")
            self.wait(MINUTE * 2)
        generate.assert_called_once()
        self.assert_nothing_went(index)


class MovesRolecrawlMakesItself(Board):
    def test_each_status_it_sets_is_known_as_its_own(self) -> None:
        index = self.role("Draft failed")
        self.wait(6)
        for was, to in (("Draft failed", "Shortlisted"), ("Shortlisted", "To add")):
            self.assertTrue(draft.set_status(index, to, only_from=was))
            self.dated(index, 0)
            now_is = cards.known(ROLE)
            self.assertEqual(now_is and now_is.status, to)
        self.wait(10)
        self.assert_nothing_went(index)

    def test_ctrl_c_on_a_draft_of_a_role_in_ready_to_apply_or_shortlisted(self) -> None:
        for was in ("Ready to apply", "Shortlisted"):
            with self.subTest(was):
                index = self.role(was, f"Acme, {was}")
                self.wait(6)
                with (
                    mock.patch.object(draft, "config", return_value=self.cfg),
                    mock.patch("sys.argv", ["draft", index.parent.name]),
                    mock.patch.object(draft, "stop_if_it_cannot_start"),
                    mock.patch.object(draft, "generate", side_effect=lambda *_: self.stopped()),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(KeyboardInterrupt),
                ):
                    draft.main()
                self.assertEqual(self.status(index), was)
                self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})

    def stopped(self) -> None:
        self.wait(10)  # the watcher sees the card in Drafting meanwhile
        raise KeyboardInterrupt

    def test_a_restored_role_keeps_what_it_has(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Not applying")
        self.wait(MINUTE + 10)
        self.assertFalse(index.exists())
        restore.restore(self.cfg, ROLE)
        self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)

    def test_a_card_a_device_left_at_an_old_status_name_and_a_draft_queued_again(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        with mock.patch.dict(names.RENAMED, {"To review": "Shortlisted"}):
            self.drag(index, "To review")
            self.wait(MINUTE + 10)
        self.assertEqual(self.status(index), "Shortlisted")
        self.assert_nothing_went(index)


class WhatAnEmployerMayHave(Board):
    def test_a_role_moved_back_from_a_column_after_applying_keeps_its_documents(self) -> None:
        for was in ("Applied", "Interviewing", "Offer", "Rejected"):
            for to in ("Shortlisted", "To add"):
                with self.subTest(f"{was} to {to}"):
                    index = self.role(was, f"{was}, {to}")
                    self.moved_back(index, to)
                    self.assertEqual(self.documents(index), DRAFTED)
                    self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))
                    self.assertEqual(self.status(index), "Shortlisted")

    def test_a_role_with_an_applied_date_keeps_them_and_the_log_says_why(self) -> None:
        index = self.role("Ready to apply", applied="2026-12-10")
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn("The employer may have its CV and cover letter, so they stay where they are.", self.log_of(index))

    def test_one_that_goes_back_in_two_steps_keeps_them(self) -> None:
        index = self.role("Applied")
        self.moved_back(index, "Ready to apply")
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})

    def test_one_whose_mark_is_still_owed_keeps_them(self) -> None:
        full = OSError(28, "No space left on device")
        for saved in (True, False):  # whether watch.json could take its name
            with self.subTest(saved=saved):
                index = self.role("Applied", f"Acme, {saved}")
                refused = (
                    contextlib.nullcontext() if saved else mock.patch.object(watch, "save_state", side_effect=full)
                )
                with mock.patch.object(binned, "mark", side_effect=full), refused, self.assertLogs("watch"):
                    self.moved_back(index, "Ready to apply")
                    self.moved_back(index, "Shortlisted")
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertEqual(self.in_bin(index.parent.name), {})

    def test_what_the_letter_they_may_have_used_stays_in_the_note_when_the_company_is_researched_again(self) -> None:
        index = self.role("Applied")
        self.moved_back(index, "To add")
        sections = roles.sections(self.note(index))[1]
        self.assertIn("They map hospitals", sections[self.reason])
        self.assertNotIn(f"Prepared {roles.REASONS}.", self.note(index, self.prepared))
        self.assertIn(CV, sections[roles.DOCUMENTS])


class AStopHalfway(Board):
    def test_one_between_the_bin_and_the_log_still_says_where_the_documents_are(self) -> None:
        for step in ("log_line", "taken"):
            with self.subTest(step):
                index = self.role("Ready to apply", f"Acme, {step}")
                self.wait(6)
                self.drag(index, "Shortlisted")
                where = cards if step == "taken" else roles if self.EARLIER else layout
                stopped = mock.patch.object(where, step, side_effect=KeyboardInterrupt)
                with stopped, self.assertRaises(KeyboardInterrupt):
                    self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), [])
                watch.beat(False, self.now)
                self.watcher = self.start()
                self.wait(MINUTE + 10)
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": DRAFTED})
                self.assertNotIn("are not in", self.log_of(index))
                self.assertEqual(self.log_of(index).count("its CV and cover letter are in the bin, `"), 1)
                sections = roles.sections(self.note(index))[1]
                if self.EARLIER:
                    self.assertIn("They map hospitals", sections[roles.EARLIER])
                else:
                    self.assertEqual(sections[layout.REASON], layout.NO_REASON)

    def test_one_before_the_copies_were_in_the_bin_takes_no_research_without_them(self) -> None:
        def none(item: Path, called: dict[Path, str]) -> None:
            pass

        def one_cut_off(item: Path, called: dict[Path, str]) -> None:
            for p, name in called.items():
                (item / name).write_bytes(p.read_bytes()[:40])

        def all_but_one(item: Path, called: dict[Path, str]) -> None:
            for p, name in list(called.items())[1:]:
                (item / name).write_bytes(p.read_bytes())

        for copied in (none, one_cut_off, all_but_one):
            for ends in (KeyboardInterrupt, binned.BinError):  # the watcher is killed, or the bin's drive drops out
                with self.subTest(copied.__name__, ends=ends.__name__):
                    self.claude.reset_mock()
                    index = self.role("Shortlisted", f"Acme, {copied.__name__} {ends.__name__}", documents=False)
                    before = self.note(index, roles.COMPANY)
                    fill = mock.patch.object(binned, "_fill", side_effect=self.stopped(copied, ends))
                    with fill, self.assertLogs("watch"):
                        self.moved_back(index, "To add")
                    self.assertEqual(self.note(index, roles.COMPANY), before)
                    self.watcher = self.start()
                    self.wait(MINUTE * 2)
                    self.assertIn("New mission", self.note(index, roles.COMPANY))
                    self.claude.assert_called_once()
                    self.assertEqual(self.in_bin(index.parent.name)["Research"], self.researched)
                    said = re.findall(r"`[^`]*/(\.bin/[^`]*)`", self.log_of(index))[
                        -1
                    ]  # of the new research, not the first
                    self.assertEqual((self.root / said / "Company.md").read_text(encoding="utf-8"), before)

    def stopped(
        self, copied: Callable[[Path, dict[Path, str]], None], ends: type[BaseException], says: bool = True
    ) -> Any:
        """binned._fill as a kill, or a drive that drops out, leaves it: nothing is tidied. `says` is for its text."""

        def fill(item: Path, called: dict[Path, str], about: str, *_: Any) -> None:
            if says:
                files.write_text(item / binned.ABOUT, about)
            copied(item, called)
            raise ends("stopped")

        return fill

    def test_an_item_of_the_bin_without_its_files_is_not_said_to_have_the_documents(self) -> None:
        def nothing(_: Path, called: dict[Path, str]) -> None:
            for p in called:
                p.unlink()  # as when you move them yourself meanwhile

        for says in (True, False):
            with self.subTest(says=says):
                index = self.role("Ready to apply", f"Acme, {says}")
                self.wait(6)
                self.drag(index, "Shortlisted")
                fill = mock.patch.object(binned, "_fill", side_effect=self.stopped(nothing, KeyboardInterrupt, says))
                with fill, self.assertRaises(KeyboardInterrupt):
                    self.wait(MINUTE + 10)
                watch.beat(False, self.now)
                self.watcher = self.start()
                self.wait(MINUTE + 10)
                self.assertEqual(self.in_bin(index.parent.name), {"CV and cover letter": []})
                self.assertNotIn("cover letter are in the bin", self.log_of(index))
                self.assertIn("Its CV and cover letter are not in", self.log_of(index))

    def test_documents_you_took_away_yourself_are_not_said_to_be_in_an_older_item_of_the_bin(self) -> None:
        index = self.role("Ready to apply")
        self.moved_back(index, "Shortlisted")
        self.drag(index, "Ready to apply")
        self.wait(20)
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertIn("Its CV and cover letter are not in", self.log_of(index))


class ACardThatMovesMeanwhile(Board):
    def test_a_card_moved_back_during_its_draft_keeps_what_the_draft_writes(self) -> None:
        for to in ("Shortlisted", "To add"):
            with self.subTest(to):
                self.claude.reset_mock()
                index = self.role("To draft", f"Acme, {to}")
                ends = threading.Event()
                self.addCleanup(ends.set)
                with mock.patch.object(draft, "generate", side_effect=ended(ends)):
                    self.assertTrue(self.watcher.look())
                    self.assertEqual(self.status(index), "Drafting")
                    self.now += 10
                    for step in ("Ready to apply", to):  # through a column a draft ends in, too
                        self.drag(index, step)
                        self.now += 10
                        self.assertTrue(self.watcher.look())
                    self.now += MINUTE * 2
                    self.assertTrue(self.watcher.look())
                    self.claude.assert_not_called()  # it waits for the draft to end
                    ends.set()
                    self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertNotIn("CV and cover letter", self.in_bin(index.parent.name))
                self.assertEqual(self.claude.call_count, to == "To add")
                self.assertEqual(self.status(index), "Shortlisted")

    def test_a_card_moved_back_while_the_draft_command_is_at_work_keeps_what_it_writes(self) -> None:
        index = self.role("Drafting")
        self.wait(6)
        work = work_marks.start_work(draft.work_name(index.parent))
        assert work is not None
        for step in ("Ready to apply", "Shortlisted"):
            self.drag(index, step)
            self.wait(10)
        work_marks.end_work(work)
        self.wait(MINUTE + 10)
        self.assert_nothing_went(index)

    def test_a_card_moved_back_the_moment_its_draft_ends_is_your_move(self) -> None:
        index = self.role("To draft")
        ends = threading.Event()
        self.addCleanup(ends.set)

        def generate(*_: Any) -> draft.Outcome:
            ends.wait()
            draft.set_status(index, "Ready to apply", only_from="Drafting")
            self.dated(index, -1)
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            self.assertTrue(self.watcher.look())
            self.dated(index, 0)
            for _ in range(20):  # ten minutes of drafting
                self.now += 30
                self.assertTrue(self.watcher.look())
            ends.set()
            wait(self.watcher.drafting.values())
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_a_card_that_moves_on_at_the_very_moment_keeps_its_documents_until_that_move_is_read(self) -> None:
        index = self.role("To add")
        back = cards.Back("Ready to apply", self.now, cards.TAKE)
        self.assertFalse(undo.take_documents(self.cfg, index.parent, "Shortlisted", back, owed=False))
        self.assert_nothing_went(index)

    def test_a_card_moved_while_it_is_researched_again_stays_there_and_has_the_new_research(self) -> None:
        for to in ("Shortlisted", "Not applying", "Applied"):
            with self.subTest(to):
                index = self.role("Shortlisted", f"Acme, {to}", documents=False)
                self.claude.side_effect = self.then_drag(index, to)
                self.moved_back(index, "To add")
                if to != "Not applying":
                    self.assertEqual(self.status(index), to)
                    self.assertIn("New mission", self.note(index, roles.COMPANY))
                self.assertEqual(self.in_bin(index.parent.name), {"Research": self.researched})

    def test_one_dragged_to_to_add_again_during_it_is_not_researched_twice(self) -> None:
        index = self.role("Shortlisted", documents=False)
        self.claude.side_effect = self.then_drag(index, "To add")
        self.moved_back(index, "To add")
        self.wait(MINUTE * 2)
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_one_moved_before_claude_is_asked_costs_nothing(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def read(*_: Any, **__: Any) -> one_advert.Advert:
            self.drag(index, "Shortlisted")
            return posting()

        self.web.side_effect = read
        self.moved_back(index, "To add")
        self.assertIn(WANTED, self.note(index, self.prepared))
        self.claude.assert_not_called()
        self.assertEqual(self.in_bin(), {})

    def test_a_role_archived_during_it_gets_no_new_folder(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def archived(*_: Any) -> dict[str, str]:
            roles.archive(self.cfg, index.parent)
            return dict(NEW)

        self.claude.side_effect = archived
        self.moved_back(index, "To add")
        self.assertFalse(index.parent.exists())
        self.alert.assert_not_called()

    def test_a_card_moved_to_to_draft_during_it_is_drafted_only_after_it_ends(self) -> None:
        index = self.role("Shortlisted", documents=False)
        seen: list[str] = []

        def researched(*_: Any) -> dict[str, str]:
            self.drag(index, "To draft")
            seen.append("researched")
            return dict(NEW)

        self.claude.side_effect = researched

        def generate(*_: Any) -> draft.Outcome:
            seen.append(f"drafted with {'the new' if 'New mission' in self.note(index, roles.COMPANY) else 'the old'}")
            return draft.Outcome()

        with mock.patch.object(draft, "generate", side_effect=generate):
            self.moved_back(index, "To add")
        self.assertEqual(seen, ["researched", "drafted with the new"])

    def test_the_draft_command_waits_for_it_too(self) -> None:
        index = self.role("Shortlisted", documents=False)

        def meanwhile(*_: Any) -> dict[str, str]:
            with (
                mock.patch.object(draft, "config", return_value=self.cfg),
                mock.patch("sys.argv", ["draft", ROLE]),
                self.assertRaisesRegex(SystemExit, "is being researched again"),
            ):
                draft.main()
            return dict(NEW)

        self.claude.side_effect = meanwhile
        self.moved_back(index, "To add")
        self.claude.assert_called_once()
        self.assertEqual(self.status(index), "Shortlisted")

    def test_a_page_changed_after_the_move_keeps_the_draft(self) -> None:
        index = self.role("Ready to apply")
        self.wait(6)
        self.drag(index, "Shortlisted")
        self.wait(20)
        self.dated(index.parent / f"{LETTER}.html", 0)
        with mock.patch.object(draft, "recheck") as recheck:
            self.wait(MINUTE - 16)
        recheck.assert_not_called()
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertEqual(self.in_bin(), {})
        self.assertIn(f"`{LETTER}.html` changed after you moved the card", self.log_of(index))

    def test_a_page_edited_before_it_goes_with_the_edit_whether_or_not_its_pdf_was_printed_again(self) -> None:
        index = self.role("Ready to apply")
        with mock.patch.object(draft, "recheck", return_value=draft.Outcome()):
            self.wait(6)
            files.write_text(index.parent / f"{CV}.html", "my own words")
            self.dated(index.parent / f"{CV}.html", 0)
            self.now += 1
            self.drag(index, "Shortlisted")
            self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})
        self.assertEqual(self.binned_text("CV and cover letter", f"{CV}.html"), "my own words")


if __name__ == "__main__":
    unittest.main()
