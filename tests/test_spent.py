"""Tests for spent.py: a card you added goes to the bin once its role is there, and is never paid for twice."""

from __future__ import annotations

import errno
import json
import os
import shutil
import time
from concurrent.futures import wait
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    binned,
    cards,
    draft,
    files,
    listings,
    names,
    one_advert,
    roles,
    saved_files,
    spent,
    vault_files,
    watch,
)

from .support import StubBoard

ROLE = "Acme, Engineer - UK"
LINK = "https://jobs.example.com/a/1"
ADVERT = "Engineer\n\nWe build things."
# As Obsidian makes one of a careers page that is copied whole
PAGE = """## **Frontend Engineer**

![Acme's logo](https://acme.example/logo.png)

[Home](https://acme.example/) \\> [Careers](https://acme.example/careers?a=1&b=2#open)

---

### What you will do

- Build **accessible** pages in _TypeScript_
    - with `React` & CSS \\[our own design system\\]
1. Ship every week
- [ ] Mentor 2 people

> We hire for care, not speed. R&amp;D is 20% of our time.

| Office | Days |
| --- | --- |
| Leeds | 0–1 |

Pay: £50,000 to £60,000 🎉 [Apply now](https://acme.example/apply)
"""


class SpentBoard(StubBoard):
    """The board of support.StubBoard, with the role that an add makes and a look at what is in the bin."""

    def setUp(self) -> None:
        self.real_set_status = draft.set_status  # before StubBoard wraps it
        super().setUp()
        self.addCleanup(saved_files.saved(cards.CARDS).unlink, missing_ok=True)
        self.index = self.role(ROLE)
        self.write_ad(self.index)
        self.adding = self.add_advert(index=self.index)

    def write_ad(self, index: Path, text: str = ADVERT) -> None:
        """The role's Ad note, as an add writes it from this pasted text."""
        job = one_advert.advert(LINK, text).job
        assert job is not None
        index.with_name("Ad.md").write_text(roles.ad_note(job), encoding="utf-8")

    def at_added(self, w: watch.Watcher, name: str = "Acme", **more: str) -> Path:
        """A card that has just been added."""
        stub = self.stub(name, **more)
        self.settled(w)
        self.done(w)
        self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))
        return stub

    def later(self, w: watch.Watcher, seconds: float = spent.AFTER) -> None:
        """A look now, and one after this many seconds by the watcher's own clock."""
        w.look()
        self.t += seconds
        if any(w.waits[kind].asked for kind in (watch.ADDS, watch.AGAIN)):
            w.add_pool.run_next()  # type: ignore[attr-defined]
        wait([kind.asked for kind in w.waits.values() if kind.asked])
        w.look()

    def looks(self, w: watch.Watcher, n: int = 8) -> None:
        for _ in range(n):
            self.later(w, watch.STUB_SETTLE)
            if w.adding is not None:
                self.done(w)

    def in_bin(self, role: str = ROLE, docs: Path | None = None) -> list[Path]:
        return sorted((docs or self.tracker).glob(f".bin/{role}/*/*.md"))

    def log_of(self, home: Path | None = None) -> str:
        note = (home or self.index.parent) / "Application.md"
        return roles.sections(note.read_text(encoding="utf-8"))[1].get("Log", "") if note.exists() else ""

    def kept(self) -> dict[str, Any]:
        state: dict[str, Any] = saved_files.load_state("watch.json", {})
        return state


class GoesToTheBin(SpentBoard):
    def test_a_card_goes_a_minute_after_its_role_is_added_and_the_log_says_where(self) -> None:
        w = self.watcher()
        stub = self.at_added(w, body=ADVERT)
        text = stub.read_text(encoding="utf-8")
        self.later(w, spent.AFTER - 1)
        self.assertTrue(stub.exists())
        self.later(w, 1)
        self.assertFalse(stub.exists())
        [card] = self.in_bin()
        self.assertEqual((card.name, card.read_text(encoding="utf-8")), ("Acme.md", text))
        self.assertRegex(card.parent.name, r"^\d{4}-\d\d-\d\d-\d{6} Card you added$")
        about = (card.parent / "About this.txt").read_text(encoding="utf-8")
        self.assertIn("To put them back, move them to this folder:\n", about)
        self.assertIn(f"\n{binned.where(self.cfg, self.roles)}\n", about)
        self.assertNotIn("the role's folder", about)
        where = binned.where(self.cfg, card.parent)
        self.assertEqual(
            self.log_of().count(
                f'your card "Acme" was for this role. It and the text in it are in the bin, `{where}`.'
            ),
            1,
        )
        self.assertIn("They go for good after", self.log_of())
        self.assertEqual((self.kept()["spent"], w.spent), ({}, {}))
        self.send.assert_not_called()
        self.assertEqual(self.index.read_text(encoding="utf-8").count("status"), 1)  # nothing is written there

    def test_a_card_for_a_role_the_tracker_had_already_goes_too(self) -> None:
        for archived in (False, True):
            with self.subTest(archived=archived):
                name = "Bolt, Engineer - UK" if archived else ROLE
                index = self.role(name, archived=True) if archived else self.index
                note = index.parent / "Application.md"
                letter = f"- [[Job Search/Roles/{name}/Letter.pdf|Letter.pdf]]"
                note.write_text(f"## Documents\n\n{letter}\n", encoding="utf-8")
                self.adding.return_value = self.add.Result(self.add.TRACKED, index, archived=archived)
                w = self.watcher()
                stub = self.at_added(w, advert=f"https://jobs.example.com/{archived}")
                self.later(w)
                self.assertFalse(stub.exists())
                self.assertEqual(len(self.in_bin(name)), 1)
                self.assertIn('your card "Acme" was for this role.', self.log_of(index.parent))
                self.assertIn(letter, note.read_text(encoding="utf-8"))

    def test_two_cards_for_one_role_each_go_and_each_has_its_line(self) -> None:
        w = self.watcher()
        self.at_added(w, "Acme")
        self.at_added(w, "Acme again")
        self.later(w)
        self.assertEqual([p.name for p in self.in_bin()], ["Acme.md", "Acme again.md"])
        self.assertEqual(list(self.roles.glob("*.md")), [])
        for name in ("Acme", "Acme again"):
            self.assertEqual(self.log_of().count(f'your card "{name}" was for this role.'), 1)

    def test_the_card_waits_the_minute_again_after_a_restart_and_then_goes(self) -> None:
        stub = self.at_added(self.watcher())
        again = self.watcher()
        self.later(again, spent.AFTER - 1)
        self.assertTrue(stub.exists())
        self.later(again, 1)
        self.assertEqual((stub.exists(), len(self.in_bin())), (False, 1))


class Stays(SpentBoard):
    """A card that is not certain to be spent stays where it is, for good."""

    def test_a_card_in_add_failed_stays(self) -> None:
        same = {"outcome": self.add.TRACKED, "index": self.index, "problem": self.add.SAME_TITLE}
        for n, result in enumerate(({"outcome": self.add.FAILED, "problem": self.add.REVIEW_FAILED}, same)):
            with self.subTest(result["outcome"]):
                self.adding.return_value = self.add.Result(**result)
                stub = self.stub(f"Acme {n}")
                w = self.watcher()
                self.looks(w)
                self.assertIn('status: "Add failed"', stub.read_text(encoding="utf-8"))
        self.assertEqual((self.in_bin(), self.log_of()), ([], ""))

    def test_a_card_that_an_earlier_version_left_at_added_stays(self) -> None:
        link = f'"[[Job Search/Roles/{ROLE}/Index|{ROLE}]]"'
        stub = self.stub(status='"Added"', added=link, body="Engineer")
        text = stub.read_text(encoding="utf-8")
        for _ in range(2):  # across a restart too
            self.looks(self.watcher())
        self.assertEqual((stub.read_text(encoding="utf-8"), self.in_bin(), self.log_of()), (text, [], ""))

    def test_a_card_you_moved_renamed_or_typed_in_stays_and_is_forgotten(self) -> None:
        def renamed(stub: Path) -> Path:
            return stub.rename(stub.with_name("Acme Ltd.md"))

        def typed_in(stub: Path) -> Path:
            stub.write_text(stub.read_text(encoding="utf-8") + "\nAsk Sam about the team.\n", encoding="utf-8")
            return stub

        def marked(stub: Path) -> Path:
            stub.write_text(stub.read_text(encoding="utf-8") + "\n(!)\n", encoding="utf-8")
            return stub

        def moved(stub: Path) -> Path:
            stub.write_text(stub.read_text(encoding="utf-8").replace('"Added"', "Shortlisted"), encoding="utf-8")
            return stub

        def role_deleted(stub: Path) -> Path:
            shutil.rmtree(self.index.parent)
            return stub

        for change in (renamed, typed_in, marked, moved, role_deleted):
            with self.subTest(change.__name__):
                w = self.watcher()
                stub = change(self.at_added(w, body=ADVERT))
                text = stub.read_text(encoding="utf-8")
                self.looks(w)
                self.assertEqual((stub.read_text(encoding="utf-8"), self.in_bin()), (text, []))
                self.assertEqual((w.spent, self.kept()["spent"]), ({}, {}))
                stub.unlink()

    def test_a_date_or_a_time_you_type_in_a_property_keeps_the_card(self) -> None:
        for typed in ("call: 2026-12-29", "call: 10:30", "closes: 29 December 2026", "call:"):
            with self.subTest(typed):
                w = self.watcher()
                stub = self.at_added(w)
                text = stub.read_text(encoding="utf-8").replace("\nlocation:", f"\n{typed}\nlocation:")
                stub.write_text(text, encoding="utf-8")
                self.later(w)
                self.assertEqual((stub.exists(), w.spent, self.in_bin()), (True, {}, []))
                stub.unlink()

    def test_a_card_whose_text_is_not_the_advert_in_the_role_stays(self) -> None:
        stub = self.stub(body="Designer\n\nWe draw things.")
        self.looks(self.watcher())
        self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))
        self.assertEqual((self.in_bin(), self.log_of()), ([], ""))

    def test_a_link_in_single_quotes_does_not_keep_a_card_with_text(self) -> None:
        w = self.watcher()
        stub = self.at_added(w, advert=f"'{LINK}'", body=ADVERT)
        self.later(w)
        self.assertFalse(stub.exists())

    def test_a_card_whose_role_lost_its_ad_note_keeps_the_text(self) -> None:
        w = self.watcher()
        stub = self.at_added(w, body=ADVERT)
        self.index.with_name("Ad.md").unlink()
        self.later(w)
        self.assertEqual((stub.exists(), self.in_bin()), (True, []))

    def test_a_whole_page_pasted_as_markdown_goes(self) -> None:
        self.write_ad(self.index, PAGE)
        w = self.watcher()
        stub = self.at_added(w, body=PAGE)
        self.later(w)
        self.assertEqual((stub.exists(), len(self.in_bin())), (False, 1))

    def test_text_that_cleaning_the_advert_took_out_keeps_the_card(self) -> None:
        for n, more in enumerate(
            (
                "Ask Sam <sam@acme.example>",
                "See <https://acme.example/team>",
                "<span style='display:none'>Sam knows them</span>",
                "Pay < 50 and > 40",
                "```Sam knows them\nx = 1\n```",
                "word " * (listings.MAX_ADVERT // 5) + "Sam knows them",
            )
        ):
            with self.subTest(more[:40]):
                self.write_ad(self.index, f"{ADVERT}\n\n{more}")
                w = self.watcher()
                stub = self.at_added(w, f"Acme {n}", body=f"{ADVERT}\n\n{more}")
                self.later(w)
                self.assertEqual((stub.exists(), self.in_bin()), (True, []))

    def test_a_property_of_yours_with_a_value_keeps_the_card_also_when_typed_before_it_was_taken(self) -> None:
        for n, (key, value, stays) in enumerate(
            (
                ("referral", "Sam", True),
                ("seen", "2026-12-20", True),
                ("tags", "\n  - friends", True),
                ("location", "Leeds", True),
                ("draft_when_added", "false # ask Sam first", True),
                ("referral", "", False),
                ("draft_when_added", "true", False),
            )
        ):
            with self.subTest(key, value=value):
                w = self.watcher()
                stub = self.at_added(w, f"Acme {n}", **{key: value})
                self.later(w)
                self.assertEqual((stub.exists(), len(self.in_bin())), (stays, 0 if stays else n - 4))

    def test_what_you_type_in_a_card_while_it_is_added_keeps_it(self) -> None:
        stub = self.stub(body=ADVERT)

        def typed(*_: object, **__: object) -> Any:
            stub.write_text(stub.read_text(encoding="utf-8") + "\nSam knows them.\n", encoding="utf-8")
            return self.add.Result(self.add.ADDED, self.index)

        self.adding.side_effect = typed
        self.looks(self.watcher())
        self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))
        self.assertEqual(self.in_bin(), [])

    def test_a_card_renamed_while_it_is_added_stays_under_its_new_name(self) -> None:
        stub = self.stub()

        def renamed(*_: object, **__: object) -> Any:
            stub.rename(self.roles / "Acme Ltd.md")
            return self.add.Result(self.add.ADDED, self.index)

        self.adding.side_effect = renamed
        self.looks(self.watcher())
        self.assertIn('status: "Added"', (self.roles / "Acme Ltd.md").read_text(encoding="utf-8"))
        self.assertEqual(self.in_bin(), [])

    def test_a_card_another_program_is_writing_is_not_given_up(self) -> None:
        w = self.watcher()
        stub = self.at_added(w)
        text = stub.read_text(encoding="utf-8")
        stub.write_text("", encoding="utf-8")
        self.later(w)
        self.assertIn("Acme.md", w.spent)
        stub.write_text(text, encoding="utf-8")
        self.later(w)
        self.assertEqual(len(self.in_bin()), 1)

    def test_obsidian_writing_the_properties_in_its_own_way_does_not_keep_the_card(self) -> None:
        w = self.watcher()
        stub = self.at_added(w)
        stub.write_text(stub.read_text(encoding="utf-8").replace('"Added"', "Added"), encoding="utf-8")
        self.later(w)
        self.assertEqual(len(self.in_bin()), 1)


class TriedAgain(SpentBoard):
    """A card that cannot be moved yet stays at Added, and goes later: after a restart too."""

    def full(self) -> Any:
        full_disk = OSError(errno.ENOSPC, "No space left on device")
        return mock.patch.object(binned, "_move", side_effect=full_disk)

    def test_a_card_that_cannot_be_moved_stays_whole_and_goes_once_it_can(self) -> None:
        for restart in (False, True):
            with self.subTest(restart=restart):
                w = self.watcher()
                stub = self.at_added(w)
                text = stub.read_text(encoding="utf-8")
                before = len(self.in_bin())
                with self.full(), self.assertLogs("watch", "WARNING") as logged:
                    self.looks(w)
                self.assertEqual(len([x for x in logged.output if "cannot take the card" in x]), 1)
                self.assertEqual((stub.read_text(encoding="utf-8"), len(self.in_bin())), (text, before))
                self.assertIn("could not be moved to the bin yet. The disk is full", self.log_of())
                w = self.watcher() if restart else w
                self.looks(w, 4)
                self.assertEqual((stub.exists(), len(self.in_bin())), (False, before + 1))
                self.assertEqual(self.kept()["spent"], {})
                shutil.rmtree(self.tracker / ".bin")

    def test_it_is_tried_once_a_minute_and_not_at_every_look(self) -> None:
        w = self.watcher()
        self.at_added(w)
        with self.full() as move, self.assertLogs("watch", "WARNING"):
            self.later(w)
            for _ in range(5):
                w.look()
            self.assertEqual(move.call_count, 1)
            self.later(w, watch.UNDO_AGAIN)
            self.assertEqual(move.call_count, 2)

    def test_a_watcher_stopped_just_before_or_after_the_card_says_added_pays_once_and_clears_it_away(self) -> None:
        for written in (False, True):
            with self.subTest(written=written):

                def killed(index: Path, new: str, only_from: str, fields: Any = None, done: bool = written) -> bool:
                    if new != names.ADDED or done:
                        self.real_set_status(index, new, only_from, fields)
                    if new == names.ADDED:
                        raise KeyboardInterrupt
                    return True

                def paid(*_: object, reviewed: Any, **__: object) -> Any:
                    reviewed()
                    return self.add.Result(self.add.ADDED, self.index)

                self.adding.reset_mock()
                self.adding.side_effect = paid
                stub = self.stub(advert=f"https://jobs.example.com/{written}")
                self.set_status.side_effect = killed
                w = self.watcher()
                self.settled(w)
                w.add_pool.run_next()  # type: ignore[attr-defined]
                self.set_status.side_effect = self.real_set_status
                self.looks(self.watcher())  # started again, with the end of that add never seen
                self.adding.assert_called_once()
                self.assertFalse(stub.exists())
                self.assertEqual((self.kept()["owed"], self.kept()["spent"]), ({}, {}))
        self.send.assert_not_called()

    def test_what_is_owed_to_a_card_goes_with_it(self) -> None:
        for during_the_add in (False, True):  # you delete the card then, or the watcher stops just after Added
            with self.subTest(during_the_add=during_the_add):
                link = f"https://jobs.example.com/{during_the_add}"
                stub = self.stub(advert=link)

                def deleted(*_: object, gone: Path = stub, **__: object) -> Any:
                    gone.unlink()
                    return self.add.Result(self.add.ADDED, self.index)

                def killed(index: Path, new: str, only_from: str, fields: Any = None) -> bool:
                    done = self.real_set_status(index, new, only_from, fields)
                    if new == names.ADDED:
                        raise KeyboardInterrupt
                    return done

                w = self.watcher()
                if during_the_add:
                    self.adding.side_effect = deleted
                    self.settled(w)
                    w.add_pool.run_next()  # type: ignore[attr-defined]
                    self.later(w)  # the first look finds the card gone before it reads how the add ended
                    self.assertFalse(stub.exists() or self.in_bin())
                else:
                    self.set_status.side_effect = killed
                    self.settled(w)
                    w.add_pool.run_next()  # type: ignore[attr-defined]
                    self.set_status.side_effect = self.real_set_status
                    self.assertEqual(self.kept()["owed"]["Acme.md"]["status"], names.ADDED)
                    stub.unlink()
                    another = self.stub("Bolt", advert=link)
                    w = self.watcher()
                    w.look()
                    another.unlink()
                self.assertEqual((w.owed, w.spent, self.kept()["owed"]), ({}, {}, {}))
                self.adding.side_effect = None

    def test_it_is_said_once_in_the_log_of_the_role_however_often_the_watcher_starts(self) -> None:
        self.at_added(self.watcher())
        with self.full(), self.assertLogs("watch", "WARNING"):
            for _ in range(3):
                self.looks(self.watcher())
        self.assertEqual(self.log_of().count("could not be moved to the bin yet"), 1)

    def test_a_documents_dir_that_is_away_is_waited_for_and_never_made(self) -> None:
        docs = Path(self.tmp.name) / "drive" / "Documents"
        self.cfg |= {"apps_dir": docs}
        w = self.watcher()
        stub = self.at_added(w)
        with self.assertLogs("watch", "WARNING"):
            self.looks(w)
        self.assertEqual((stub.exists(), docs.parent.exists()), (True, False))
        self.assertIn("documents_dir", self.log_of())
        docs.mkdir(parents=True)
        self.looks(self.watcher(), 4)
        self.assertEqual((stub.exists(), len(self.in_bin(docs=docs))), (False, 1))

    def test_an_empty_documents_dir_is_the_place_of_a_drive_that_is_away_once_a_role_was_drafted(self) -> None:
        docs = Path(self.tmp.name) / "Documents"
        docs.mkdir()
        self.cfg |= {"apps_dir": docs}
        w = self.watcher()
        stub = self.at_added(w)
        text = self.index.read_text(encoding="utf-8")
        cards.keep(ROLE, cards.Card(names.READY_TO_APPLY, time.time(), cards.rest_of(text)))
        self.index.write_text(text.replace("Shortlisted", names.READY_TO_APPLY), encoding="utf-8")
        os.utime(self.index, (time.time() - 60,) * 2)
        with self.assertLogs("watch", "WARNING"):
            self.looks(w)
        self.assertEqual((stub.exists(), list(docs.iterdir())), (True, []))
        (docs / ROLE).mkdir()
        self.looks(w, 4)
        self.assertEqual((stub.exists(), len(self.in_bin(docs=docs))), (False, 1))

    def test_a_stop_after_the_move_and_before_the_log_leaves_the_line_to_the_next_watcher(self) -> None:
        w = self.watcher()
        stub = self.at_added(w)
        with mock.patch.object(spent, "_log", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.later(w)
        self.assertEqual((stub.exists(), len(self.in_bin()), self.log_of()), (False, 1, ""))
        self.looks(self.watcher(), 2)
        self.assertEqual(self.log_of().count("are in the bin"), 1)
        self.assertEqual((len(self.in_bin()), self.kept()["spent"]), (1, {}))

    def test_a_stop_after_the_log_and_before_watch_json_logs_nothing_twice(self) -> None:
        w = self.watcher()
        self.at_added(w)
        with mock.patch.object(w, "save_owed", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.later(w)
        self.assertEqual(self.log_of().count("are in the bin"), 1)
        self.looks(self.watcher(), 2)
        self.assertEqual((self.log_of().count("are in the bin"), self.kept()["spent"]), (1, {}))

    def test_a_log_that_cannot_be_written_gets_its_line_later(self) -> None:
        w = self.watcher()
        self.at_added(w)
        full_disk = OSError(errno.ENOSPC, "No space left on device")
        with (
            mock.patch.object(vault_files, "change_note", side_effect=full_disk),
            self.assertLogs("watch", "WARNING"),
        ):
            self.later(w)
        self.assertEqual((len(self.in_bin()), self.log_of()), (1, ""))
        self.looks(w, 4)
        self.assertEqual((self.log_of().count("are in the bin"), len(self.in_bin())), (1, 1))

    def test_a_log_held_for_a_moment_never_says_that_a_card_which_moved_could_not_be(self) -> None:
        w = self.watcher()
        self.at_added(w)
        held = [PermissionError("held"), mock.DEFAULT]
        with (
            mock.patch.object(vault_files, "change_note", wraps=vault_files.change_note, side_effect=held),
            self.assertLogs("watch", "WARNING"),
        ):
            self.later(w)
        self.looks(w, 4)
        self.assertNotIn("could not be moved", self.log_of())
        self.assertEqual(self.log_of().count("are in the bin"), 1)

    def test_a_card_whose_note_could_not_say_added_at_first_goes_once_it_does(self) -> None:
        refused = [PermissionError("read-only")]

        def write(index: Path, new: str, only_from: str, fields: Any = None) -> bool:
            if new == names.ADDED and refused:
                raise refused.pop()
            return self.real_set_status(index, new, only_from, fields)

        self.set_status.side_effect = write
        stub = self.stub()
        with self.assertLogs("watch", "ERROR"):
            self.looks(self.watcher())
        self.assertEqual((stub.exists(), len(self.in_bin()), self.adding.call_count), (False, 1, 1))

    def test_a_card_you_delete_is_not_said_to_be_in_the_bin_for_another_card_that_is(self) -> None:
        w = self.watcher()
        self.at_added(w, "Acme again").unlink()
        self.at_added(w, "Acme")
        self.assertNotIn("Acme again.md", w.spent)
        self.at_added(w, "Acme once more")
        self.later(w, spent.AFTER - 1)  # Acme has gone, and this one waits
        w.spent["Acme by hand.md"] = w.spent["Acme once more.md"]
        self.later(w)
        self.assertEqual(self.log_of().count("are in the bin"), 2)
        self.assertNotIn("by hand", self.log_of())
        self.assertEqual(w.spent, {})

    def test_a_move_to_another_disk_that_was_cut_off_after_its_copy_is_done_again(self) -> None:
        w = self.watcher()
        stub = self.at_added(w)
        copy = self.tracker / ".bin" / ROLE / f"{binned.now():{binned.STAMP}} {spent.WHAT}"
        copy.mkdir(parents=True)
        shutil.copy2(stub, copy)
        files.write_text(copy / binned.ABOUT, "Card you added\n\nFiles:\n- Acme.md\n")
        self.later(self.watcher())
        self.assertFalse(stub.exists())

    def test_what_watch_json_cannot_take_yet_is_kept_in_memory(self) -> None:
        w = self.watcher()
        full_disk = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(watch, "save_state", side_effect=full_disk), self.assertLogs("watch", "ERROR"):
            stub = self.at_added(w)
        w.look()  # there is room again
        self.assertEqual(self.kept()["spent"]["Acme.md"]["role"], ROLE)
        self.later(w)
        self.assertFalse(stub.exists())

    def test_a_damaged_entry_is_dropped_and_the_card_stays(self) -> None:
        good = {"role": ROLE, "says": "0" * 16, "since": 1.0}
        damaged: list[Any] = [None, "x", [], {}, good | {"since": "x"}, good | {"role": ""}, good | {"more": 1}]
        damaged += [good | {"since": time.time() * 2}, {"role": ROLE}]
        stub = self.stub(status='"Added"')
        for entry in damaged:
            with self.subTest(entry):
                saved_files.save_state("watch.json", {"spent": {"Acme.md": entry}, "added": {LINK: 3}})
                w = self.watcher()
                self.assertEqual((w.spent, w.added), ({}, {}))
                self.later(w)
                self.assertTrue(stub.exists())
        saved_files.saved("watch.json").write_text(json.dumps({"spent": [1], "added": None}), encoding="utf-8")
        self.assertEqual(self.watcher().spent, {})


class ComesBack(SpentBoard):
    """A card that a sync tool brings back is never added, and paid for, again."""

    def spent_one(self, w: watch.Watcher) -> str:
        """A card that has gone to the bin. Returns its text from before it was added."""
        stub = self.stub(body=ADVERT)
        text = stub.read_text(encoding="utf-8")
        self.settled(w)
        self.done(w)
        self.later(w)
        self.assertEqual((stub.exists(), self.adding.call_count), (False, 1))
        self.binned_at(binned.now() - timedelta(minutes=5))
        return text

    def binned_at(self, when: datetime) -> None:
        """Give the one card in the bin another time, as a test has no minutes to wait."""
        [card] = self.in_bin()
        card.parent.rename(card.parent.with_name(f"{when:{binned.STAMP}} {spent.WHAT}"))

    def test_one_at_to_add_or_adding_goes_to_added_with_nothing_read_or_asked(self) -> None:
        w = self.watcher()
        text = self.spent_one(w)
        in_conflict = "Acme.sync-conflict-20261224-101500-ABCDEFG"
        for name, status in (("Acme", "To add"), ("Acme", "Adding"), (in_conflict, "To add")):
            for restart in (False, True):
                with self.subTest(name, status=status, restart=restart):
                    stub = self.roles / f"{name}.md"
                    stub.write_text(text.replace("status: To add", f"status: {status}"), encoding="utf-8")
                    w = self.watcher() if restart else w
                    self.looks(w, 2)
                    self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))
                    self.assertIn(f"/{ROLE}/Index|", stub.read_text(encoding="utf-8"))
                    self.adding.assert_called_once()  # for the card itself
                    stub.unlink()
        self.send.assert_not_called()

    def test_the_same_card_back_within_a_day_stays_at_added_so_nothing_goes_round_in_circles(self) -> None:
        w = self.watcher()
        text = self.spent_one(w)
        for _ in range(3):
            stub = self.stub()
            stub.write_text(text, encoding="utf-8")
            self.looks(w)
            self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))
        self.assertEqual((len(self.in_bin()), self.log_of().count("are in the bin")), (1, 1))
        self.assertEqual(w.spent, {})

    def test_the_same_card_made_again_after_a_day_goes_to_the_bin_again(self) -> None:
        w = self.watcher()
        text = self.spent_one(w)
        self.binned_at(binned.now() - timedelta(days=2))
        self.stub().write_text(text, encoding="utf-8")
        self.looks(w)
        self.assertEqual((len(self.in_bin()), self.adding.call_count), (2, 1))

    def test_one_that_comes_back_at_added_stays(self) -> None:
        w = self.watcher()
        self.spent_one(w)
        [card] = self.in_bin()
        back = self.roles / "Acme.md"
        shutil.copy2(card, back)
        self.looks(w)
        self.assertTrue(back.exists())
        self.assertEqual(len(self.in_bin()), 1)

    def test_another_advert_at_the_same_link_goes_to_add_failed_with_its_text(self) -> None:
        w = self.watcher()
        self.spent_one(w)
        stub = self.stub("Acme 2", body="Designer\n\nWe draw things.")
        self.looks(w)
        text = stub.read_text(encoding="utf-8")
        self.assertIn('status: "Add failed"', text)
        self.assertIn(f'why_failed: "{self.add.SAME_LINK} The link in added opens the role it has."', text)
        self.assertIn(f"/{ROLE}/Index|", text)
        self.assertTrue(text.endswith("Designer\n\nWe draw things."))
        self.assertEqual((self.adding.call_count, len(self.in_bin())), (1, 1))
        self.send.assert_called_once()

    def test_when_the_role_is_gone_you_are_asked_before_it_is_paid_for_again(self) -> None:
        w = self.watcher()
        text = self.spent_one(w)
        shutil.rmtree(self.index.parent)
        stub = self.stub()
        stub.write_text(text, encoding="utf-8")
        self.looks(w)
        self.assertEqual(self.adding.call_count, 1)
        failed = stub.read_text(encoding="utf-8")
        self.assertIn('status: "Add failed"', failed)
        self.assertIn(f'why_failed: "{self.add.ADDED_BEFORE}"', failed)
        self.send.assert_called_once()
        self.adding.return_value = self.add.Result(self.add.ADDED, self.role(ROLE))
        stub.write_text(failed.replace('"Add failed"', "To add"), encoding="utf-8")
        self.looks(w, 2)
        self.assertEqual(self.adding.call_count, 2)
        self.assertIn('status: "Added"', stub.read_text(encoding="utf-8"))

    def test_a_card_that_failed_before_an_upgrade_is_still_taken_for_your_yes(self) -> None:
        w = self.watcher()
        self.spent_one(w)
        shutil.rmtree(self.index.parent)
        self.stub(
            why_failed='"An advert with this link was added before, and its role is no longer in the tracker. If a sync '
            'tool brought this card back, delete it. To add the advert again, move the card back to To add."'
        )
        self.adding.return_value = self.add.Result(self.add.ADDED, self.role(ROLE))
        self.looks(w, 2)
        self.assertEqual(self.adding.call_count, 2)

    def test_a_card_that_failed_once_before_it_was_added_is_not_taken_for_your_yes(self) -> None:
        w = self.watcher()
        self.spent_one(w)
        shutil.rmtree(self.index.parent)
        self.stub(why_failed='"The page gave no answer, or an error. Check the link."')
        self.looks(w)
        self.assertEqual(self.adding.call_count, 1)

    def test_a_yes_is_not_asked_for_again_when_claude_is_out_of_reach(self) -> None:
        from rolecrawl import llm

        w = self.watcher()
        self.spent_one(w)
        shutil.rmtree(self.index.parent)
        self.stub(why_failed=f'"{self.add.ADDED_BEFORE}"')
        self.adding.side_effect = llm.UnavailableError("Claude is signed out")
        self.looks(w, 2)
        w.waits[watch.ADDS].until, self.adding.side_effect = 0.0, None
        self.adding.return_value = self.add.Result(self.add.ADDED, self.role(ROLE))
        self.looks(w, 2)
        self.assertEqual(self.adding.call_count, 3)
