"""Tests for undo.py and cards.py: what is known of a card once `init` has written its notes again."""

from __future__ import annotations

import itertools
import os
import re
import tempfile
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    draft,
    files,
    headings,
    layout,
    properties,
    roles,
    saved_files,
    watch,
    work_marks,
    yaml_text,
)

from .support import DRAFTED, LINK, MINUTE, NEW, ROLE, Board


class AfterNotesGetTheirNewNames(Board):
    """`init` writes every note again with `dealbreaker`: that is no move of yours, and hides none (decision 0044)."""

    def older(self, status: str, name: str = ROLE) -> Path:
        """A role whose notes are as the version before wrote them, with a reason typed in, and seen by its watcher."""
        index = self.role(status, name)
        text = index.read_text(encoding="utf-8")
        text = re.sub(r"(?m)^dealbreaker:.*$", 'why_not: "Too far"', text)
        files.write_text(index, text.replace("\n---\n", "\ntags:\n  - job-role\n---\n", 1))
        company = index.with_name("Company.md")
        text = files.note_text(company).replace("\n---\n", '\ndepth: "deep"\n---\n', 1)
        files.write_text(company, text.replace("Full research", "Researched"))
        for note in (index, company):
            self.dated(note, -600)
        return index

    def init(self, *left: Path) -> None:
        """What init does to the notes once you say yes, and the notes it has to leave."""
        with mock.patch.object(headings, "BACKUPS", self.root.parent / "backups"):
            todo = properties.find(self.cfg, headings.notes(self.cfg)).notes
            done = headings.apply(self.cfg, todo, [properties.brought_up])
        self.assertEqual(done.left, list(left))

    def changed_elsewhere(self, text: str) -> str:
        """An Index note as init leaves it on another device."""
        return properties.brought_up(self.cfg, Path("Index.md"), text)

    def test_a_card_moved_back_right_after_the_update_is_your_move_before_init_and_after_it(self) -> None:
        for name, runs in (("Acme, before", False), ("Acme, after", True)):
            with self.subTest(name):
                index = self.older("Ready to apply", name)
                self.wait(6)
                if runs:
                    self.init()
                    self.assertIn('dealbreaker: "Too far"', index.read_text(encoding="utf-8"))
                self.moved_back(index, "Shortlisted")
                self.assertEqual(self.in_bin(name), {"CV and cover letter": DRAFTED})

    def test_a_move_that_comes_with_what_init_changed_on_another_device_is_still_your_move(self) -> None:
        for name, tags in (
            ("Acme, ours", "  - job-role"),
            ("Acme, yours after it", "  - job-role\n  - dream"),
            ("Acme, yours before it", "  - dream\n  - job-role"),
        ):
            with self.subTest(name):
                index = self.older("Ready to apply", name)
                files.write_text(index, files.note_text(index).replace("  - job-role", tags))
                self.dated(index, -600)
                self.moved_back(index, "Shortlisted", self.changed_elsewhere)
                self.assertNotIn("job-role", files.note_text(index))
                self.assertEqual("  - dream" in files.note_text(index), "dream" in tags)
                self.assertEqual(self.in_bin(name), {"CV and cover letter": DRAFTED})

    def test_a_tag_of_yours_that_came_with_it_is_a_change_of_its_own(self) -> None:
        index = self.older("Ready to apply")
        self.moved_back(
            index, "Shortlisted", lambda t: self.changed_elsewhere(t.replace("  - job-role", "  - job-role\n  - dream"))
        )
        self.assertEqual(self.documents(index), DRAFTED)
        self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_fingerprint_another_version_made_of_the_same_note_makes_no_move_uncertain(self) -> None:
        index = self.older("Ready to apply")  # you had taken rolecrawl's tag out, so before it counted for nothing
        self.wait(6)
        known = cards.known(ROLE)
        assert known is not None
        cards.keep(ROLE, replace(known, rest="as before", saved=index.stat().st_mtime))
        self.watcher = self.start()
        self.moved_back(index, "Shortlisted")
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_all_that_is_known_of_a_card_but_its_time_is_the_same_after_init(self) -> None:
        since = self.now - 30
        kept: dict[str, dict[str, Any]] = {
            "Shortlisted": {"undated": True, "back": cards.Back("Ready to apply", since, cards.TAKE)},
            "To add": {"back": cards.Back("Draft failed", since, cards.LATE, research=True)},
            "Applied": {"applied": "2026-12-01", "sent": since},
            "Interviewing": {"sent": since},
        }
        for status, more in kept.items():
            with self.subTest(status):
                name = f"Acme, {status}"
                index = self.older(status, name)
                self.dated(index, -30)
                rest, link = cards.rest_of(files.note_text(index)), cards.advert_in(files.note_text(index))
                self.assertEqual(link, LINK)
                cards.keep(name, cards.Card(status, since, rest, link=link, **more))
                cards.answered(name, {"research": NEW})
                ad = files.note_text(index.with_name("Ad.md"))
                before = cards._entry(name)
                self.assertIn("wrote", before)
                self.init()
                self.assertEqual(cards._entry(name), before | {"saved": index.stat().st_mtime})
                self.assertTrue(cards.is_ours(name, roles.AD, roles.ad_text(ad)))
                for note in (roles.COMPANY, self.prepared):
                    wrote = layout.marks(note, files.note_text(index.with_name(f"{note}.md")))
                    self.assertNotEqual([h for h, text in wrote.items() if cards.is_ours(name, h, text)], [])

    def test_init_keeps_of_any_move_what_the_next_look_of_the_watcher_would_have_kept(self) -> None:
        index = self.older("Shortlisted")
        note, day = files.note_text(index), 24 * 3600.0
        columns = ("To add", "Shortlisted", "Ready to apply", "Applied", "Interviewing")
        moves = itertools.product(columns, columns, (False, True), (5.0, 3 * day), (-10.0, -2 * day, -9 * day))
        for was, to, edited, looked, saved in moves:
            for ahead in (0.0, 5 * day) if saved == -10.0 else (0.0,):  # the clock was wrong when it was kept
                with self.subTest(was=was, to=to, edited=edited, looked=looked, saved=saved, ahead=ahead):
                    before = re.sub(r"(?m)^status:.*$", f"status: {was}", note)
                    dates: dict[str, Any] = (
                        {"applied": "2026-12-01", "sent": self.now - 6 * day} if was == "Applied" else {}
                    )
                    card = cards.Card(was, self.now - 5 * day + 2 * ahead, cards.rest_of(before), link=LINK, **dates)
                    after = before.replace(f"status: {was}", f"status: {to}")
                    files.write_text(index, after.replace("met their", "met the") if edited else after)
                    kept = []
                    for init_first in (False, True):
                        self.dated(index, saved)
                        saved_files.save_state(cards.CARDS, {})
                        cards.keep(ROLE, card)
                        watcher = self.start()
                        watcher.seen_before = self.now - looked
                        if init_first:
                            with mock.patch.object(headings, "last_look", return_value=self.now - looked):
                                self.init()
                            self.assertIn("dealbreaker:", files.note_text(index))
                        watcher.moved_back(index, ROLE, to, files.note_text(index), index.stat(), self.now)
                        kept.append({k: v for k, v in cards._entry(ROLE).items() if k != "saved"})
                    self.assertEqual(kept[1], kept[0])

    def test_init_asks_of_a_card_from_before_whether_it_ever_left_applied_as_that_look_would(self) -> None:
        index = self.older("Shortlisted")
        note, day = files.note_text(index), 24 * 3600.0
        columns = ("To add", "Shortlisted", "Ready to apply", "Applied", "Interviewing")
        for was, to, marked in itertools.product(columns, columns, (False, True)):
            with self.subTest(was=was, to=to, marked=marked):
                before = re.sub(r"(?m)^status:.*$", f"status: {was}", note)
                files.write_text(index, before.replace(f"status: {was}", f"status: {to}"))
                (index.parent / binned.MARK).unlink(missing_ok=True)
                if marked:
                    binned.mark(self.cfg, ROLE)
                kept = []
                for init_first in (False, True):
                    self.dated(index, -2 * day)
                    # all that 5.10.0 kept
                    entry = {"status": was, "saved": self.now - 5 * day, "rest": cards.rest_of(before), "link": LINK}
                    saved_files.save_state(cards.CARDS, {ROLE: entry})
                    if init_first:
                        self.init()
                        self.assertIn("dealbreaker:", files.note_text(index))
                    self.start().moved_back(index, ROLE, to, files.note_text(index), index.stat(), self.now)
                    kept.append({k: v for k, v in cards._entry(ROLE).items() if k != "saved"})
                self.assertEqual(kept[1], kept[0])

    def test_a_card_from_before_that_you_applied_for_is_not_dated_after_init(self) -> None:
        for name, watching in (("Acme, watched", True), ("Acme, not watched", False)):
            with self.subTest(name):
                index = self.older("Ready to apply", name)  # it was in Applied before the watcher kept any of this
                binned.mark(self.cfg, name)
                entry = {"status": "Ready to apply", "saved": index.stat().st_mtime, "link": LINK}
                saved_files.save_state(cards.CARDS, {name: entry | {"rest": cards.rest_of(files.note_text(index))}})
                if not watching:
                    self.drag(index, "Applied")
                    self.now += 60
                self.init()
                self.watcher = self.start()
                if watching:
                    self.wait(6)
                    self.drag(index, "Applied")
                self.wait(2 * MINUTE)
                self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")

    def test_a_date_in_a_property_of_yours_alone_leaves_the_day_of_a_move_unsure(self) -> None:
        for what, line, sure in (
            ("a reason", "why_not: 2026-12-01", True),
            ("a tag", "tags:\n  - 2026-12-01", True),
            ("yours", "seen: 2026-12-01", False),
        ):
            for runs in (False, True):
                with self.subTest(what, init=runs):
                    index = self.older("Ready to apply", f"Acme, {what}, {runs}")
                    text = files.note_text(index)
                    key = line.partition(":")[0]
                    there = {"why_not": 'why_not: "Too far"', "tags": "tags:\n  - job-role"}.get(key, "status:")
                    self.assertIn(there, text)
                    files.write_text(index, text.replace(there, line if key != "seen" else f"{line}\nstatus:", 1))
                    self.dated(index, -600)
                    self.wait(6)
                    self.drag(index, "Applied")  # with the watcher off for the update
                    day = date.fromtimestamp(self.now).isoformat()
                    self.now += 3 * 24 * 3600
                    if runs:
                        self.init()
                    self.watcher = self.start()
                    self.wait(MINUTE + 10)
                    applied = yaml_text.read(files.note_text(index), "applied")
                    self.assertEqual(applied, day if sure else "")

    def test_a_date_that_waits_for_its_minute_is_still_written_after_init(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")
        day = date.fromtimestamp(self.now).isoformat()
        self.wait(20)
        self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")
        self.init()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(index))

    def test_a_card_that_left_applied_with_no_date_before_init_is_never_dated(self) -> None:
        index = self.older("Applied")
        self.wait(6)
        self.now += 3600
        self.drag(index, "Shortlisted")  # with the watcher off for the update
        self.now += 60
        self.init()
        self.watcher = self.start()
        self.wait(6)
        self.drag(index, "Applied")
        self.wait(2 * MINUTE)
        self.assertRegex(files.note_text(index), r"(?m)^applied:\s*$")

    def test_a_note_waits_while_what_is_known_of_its_card_cannot_be_saved(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")
        day, before = date.fromtimestamp(self.now).isoformat(), index.read_bytes()
        self.now += 3 * 24 * 3600
        with mock.patch.object(saved_files, "update_state", side_effect=OSError(28, "No space left on device")):
            self.init(index)
        self.assertEqual(index.read_bytes(), before)
        self.assertNotIn("depth:", files.note_text(index.with_name("Company.md")))  # no other note waits for it
        self.init(index)  # nothing is known of the card for as long as this init runs
        cards._lost.clear()  # as in the next one
        self.init()
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(index))

    def test_a_card_nothing_is_known_of_is_not_made_known_by_init(self) -> None:
        index = self.older("Applied")
        saved_files.saved(cards.CARDS).unlink()
        self.init()
        self.assertIn("dealbreaker:", files.note_text(index))
        self.assertIsNone(cards.known(ROLE))

    def test_a_status_you_are_still_typing_changes_nothing_that_is_known_of_the_card(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        before = cards._entry(ROLE)
        self.drag(index, "Short")
        self.now += 60
        self.init()
        self.assertEqual(cards._entry(ROLE), before)

    def test_a_role_you_renamed_is_known_by_its_advert_before_its_note_gets_a_new_time(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        renamed = index.parent.rename(index.parent.with_name("Acme maps, Engineer")) / "Index.md"
        self.drag(renamed, "Applied")  # with the watcher off for the update
        day = date.fromtimestamp(self.now).isoformat()
        self.now += 3 * 24 * 3600
        work = work_marks.start_work(draft.work_name(index.parent))
        assert work is not None
        self.init(renamed)  # a draft that began under the old name is still at work
        work_marks.end_work(work)
        self.init()
        self.assertIsNone(cards.known(ROLE))
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", files.note_text(renamed))

    def test_a_role_that_is_being_drafted_by_the_command_waits_wherever_its_card_is(self) -> None:
        index = self.older("Ready to apply")
        work = work_marks.start_work(draft.work_name(index.parent))
        assert work is not None
        before = {p: p.read_bytes() for p in index.parent.glob("*.md")}
        self.init(*(index.with_name(f"{note}.md") for note in (roles.INDEX, roles.COMPANY)))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        work_marks.end_work(work)
        self.init()

    def test_when_nobody_moved_a_card_nothing_is_done_in_any_column(self) -> None:
        columns = ("Shortlisted", "Ready to apply", "Draft failed", "Applied", "Interviewing")
        cards_there = {to: self.older(to, f"Acme, {to}") for to in columns}
        self.wait(6)
        for watching in (True, False):
            with self.subTest(watching=watching):
                self.init()
                if not watching:
                    self.watcher = self.start()
                self.wait(MINUTE + 10)
                for status, index in cards_there.items():
                    self.assert_nothing_went(index)
                    self.assertEqual(self.status(index), status)
                    self.assertRegex(index.read_text(encoding="utf-8"), r"(?m)^applied:\s*$")
                    known = cards.known(index.parent.name)
                    assert known is not None
                    self.assertEqual((known.status, known.back, known.applied), (status, None, ""))
                    files.write_text(index, index.read_text(encoding="utf-8").replace("dealbreaker:", "why_not:"))
                    self.dated(index, -10)

    def test_a_card_moved_to_applied_before_init_has_the_day_of_that_move(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        self.drag(index, "Applied")  # with the watcher off for the update
        day = date.fromtimestamp(self.now).isoformat()
        self.now += 3 * 24 * 3600
        self.init()
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertIn(f"\napplied: {day}\n", index.read_text(encoding="utf-8"))

    def test_a_card_moved_back_before_init_is_judged_by_when_it_moved(self) -> None:
        seen, unseen = self.older("Ready to apply", "Acme, seen"), self.older("Ready to apply", "Acme, unseen")
        logs = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(watch, "LOGS", logs))
        self.wait(6)
        watch.beat(False, self.now)
        self.drag(seen, "Shortlisted")
        self.now += 10
        self.init()  # the watcher is off for the update
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin("Acme, seen"), {"CV and cover letter": DRAFTED})
        watch.beat(False, self.now)
        self.now += 3600
        self.drag(unseen, "Shortlisted", lambda t: t.replace("dealbreaker:", "why_not:"))
        self.now += 3600
        self.init()
        watch.beat(False, self.now)
        self.watcher = self.start()
        self.wait(MINUTE + 10)
        self.assertEqual(self.documents(unseen), DRAFTED)
        self.assertIn("could have been in Applied", self.log_of(unseen))

    def test_an_old_copy_that_came_just_before_init_is_no_move_of_yours(self) -> None:
        for name, end in (("Acme, Linux", "\n"), ("Acme, Windows", "\r\n")):
            with self.subTest(name):
                index = self.older("Shortlisted", name)
                text, when = index.read_text(encoding="utf-8"), index.stat().st_mtime
                self.drag(index, "Ready to apply")
                self.wait(6)
                files.write_text(index, text.replace("\n", end))
                os.utime(index, (when, when))
                with mock.patch.object(headings, "last_look", return_value=self.now):
                    self.init()
                self.assertIn(f'dealbreaker: "Too far"{end}'.encode(), index.read_bytes())
                self.wait(MINUTE + 10)
                self.assertEqual(self.documents(index), DRAFTED)
                self.assertIn("rolecrawl was not certain that you moved it", self.log_of(index))

    def test_a_note_with_windows_line_ends_is_known_after_init_as_the_watcher_reads_it(self) -> None:
        index = self.older("Ready to apply")
        self.wait(6)
        text = index.read_text(encoding="utf-8").replace('"Too far"', '"Too far')  # a quote you never closed
        files.write_text(index, text.replace("\n", "\r\n"))
        self.dated(index, -10)
        self.init()
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual(known.saved, index.stat().st_mtime)
        self.assertEqual(known.rest, cards.rest_of(files.note_text(index)))
        self.now += 1
        self.drag(index, "Shortlisted")
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})

    def test_an_archived_role_of_the_same_name_changes_nothing_known_of_the_card(self) -> None:
        index = self.older("Ready to apply")
        archived = self.root / "Archive" / ROLE / "Index.md"
        archived.parent.mkdir(parents=True)
        files.write_text(archived, index.read_text(encoding="utf-8").replace("Ready to apply", "Not applying"))
        self.dated(archived, -600)
        self.wait(6)
        self.init()
        self.assertIn("dealbreaker:", archived.read_text(encoding="utf-8"))
        known = cards.known(ROLE)
        assert known is not None
        self.assertEqual((known.status, known.saved), ("Ready to apply", index.stat().st_mtime))

    def test_a_title_taken_out_with_it_leaves_a_later_move_yours(self) -> None:
        index = self.older("Ready to apply")
        text = index.read_text(encoding="utf-8").replace("\n---\n\n", "\n---\n\n# Acme: Engineer\n\n", 1)
        files.write_text(index, text)
        self.dated(index, -600)
        self.wait(6)
        self.now += 10
        with mock.patch.object(headings, "BACKUPS", self.root.parent / "backups"):
            headings.apply(self.cfg, [index], [properties.brought_up, headings.title_out])
        self.assertNotIn("# Acme: Engineer", index.read_text(encoding="utf-8"))
        self.now += 1
        self.drag(index, "Shortlisted")  # before the watcher has looked
        self.wait(MINUTE + 10)
        self.assertEqual(self.in_bin(), {"CV and cover letter": DRAFTED})
