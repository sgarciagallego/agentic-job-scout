"""Tests for binned.py: what goes in the bin, what it says there, and what is never deleted from it."""

from __future__ import annotations

import errno
import importlib
import os
import shutil
import tempfile
import threading
import unicodedata
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import binned, files, restore, roles, saved_files, settings, ui

from .support import (
    CFG,
    PATIENCE,
    held_files,
    index_note,
    only_in_cloud,
    own_state_folder,
    posix_only,
    windows_only,
)

ROLE = "Acme, Engineer - UK"
WHAT = "CV and cover letter"
WHY = "A new draft was ready to take their place."
BINNED = "2026-12-23 19:35:00"
ITEM = f"2026-12-23-193500 {WHAT}"
LAST_DAY = "2027-01-22"  # 30 days after BINNED: the last day it is kept


class BinCase(unittest.TestCase):
    """A vault with one role whose documents are in its own folder, a state folder of its own, and a clock to set."""

    def setUp(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-bin-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        self.state = own_state_folder(self)
        self.root = tmp / "Vault" / "Job search"
        self.docs = self.root / "Roles" / ROLE
        self.docs.mkdir(parents=True)
        self.cfg: dict[str, Any] = CFG | {
            "vault": str(tmp / "Vault"),
            "tracker_dir": self.root,
            "roles_dir": self.root / "Roles",
            "apps_dir": None,
            "keep_binned_days": 30,
        }
        self.bin = self.root / ".bin"
        self.clock = datetime.fromisoformat(BINNED)
        now = mock.patch.object(binned, "now", side_effect=lambda: self.clock)
        now.start()
        self.addCleanup(now.stop)

    def document(self, name: str = "Alex Example - Acme.html", text: str = "a CV") -> Path:
        path = self.docs / name
        self.write(path, text)
        return path

    def write(self, path: Path, text: str) -> None:
        """Write a file a minute before the test's clock. With the real time it would be newer than what is binned."""
        files.write_text(path, text)
        os.utime(path, (self.clock.timestamp() - 60, self.clock.timestamp() - 60))

    def put(self, *names: str) -> Path:
        """Bin documents of these names, made for it, at the clock's time. Returns the item's folder."""
        old = [self.document(n) for n in names or ("Alex Example - Acme.html", "Alex Example - Acme.pdf")]
        return binned.put(self.cfg, self.docs, WHAT, WHY, old).folder

    def look(self, day: str) -> None:
        """One look at the bin on `day`."""
        self.clock = datetime.fromisoformat(f"{day} 18:00:00")
        binned.empty(self.cfg)

    def look_twice(self, day: str = "2027-06-01") -> None:
        """A look on `day` and one the day after: whatever was due by `day` goes at the second."""
        self.look(day)
        self.look(f"{datetime.fromisoformat(day) + timedelta(days=1):%Y-%m-%d}")

    def tree(self, root: Path | None = None) -> list[str]:
        """Every file and folder in the bin, by its path from there."""
        root = root or self.bin
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))


class PuttingInTheBin(BinCase):
    def test_the_files_move_under_their_own_names_into_a_folder_named_by_when_and_what(self) -> None:
        item = self.put("Alex Example - Acme.html", "Alex Example - Acme.pdf")
        self.assertEqual(item, self.bin / ROLE / ITEM)
        self.assertEqual(self.tree(item), ["About this.txt", "Alex Example - Acme.html", "Alex Example - Acme.pdf"])
        self.assertEqual(list(self.docs.iterdir()), [])

    def test_about_this_says_what_why_when_it_goes_and_how_to_put_it_back(self) -> None:
        about = (self.put() / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("CV and cover letter", about)
        self.assertIn(WHY, about)
        self.assertIn("23 December 2026 at 19:35", about)
        self.assertIn("They go for good after 22 January 2027, as keep_binned_days in config.toml is 30.", about)
        self.assertIn(f"Job search/Roles/{ROLE}\n", about)
        self.assertIn("- Alex Example - Acme.html\n- Alex Example - Acme.pdf\n", about)

    def test_about_this_is_on_the_disk_before_the_first_file_moves(self) -> None:
        # Without it, a computer that loses its power can keep the files in the bin and not what says where they were.
        item, steps = self.bin / ROLE / ITEM, []
        with mock.patch.object(
            os, "fsync", side_effect=lambda _: steps.append((self.tree(item), files.read_text(item / binned.ABOUT)))
        ):
            self.put()
        self.assertEqual(steps[:1], [([binned.ABOUT], files.read_text(item / binned.ABOUT))])

    def test_a_file_that_was_not_in_the_role_s_folder_is_put_back_to_the_one_it_was_in(self) -> None:
        card = self.root / "Roles" / "Acme.md"
        self.write(card, "a card")
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [card], back=card.parent)
        self.assertEqual(item.folder, self.bin / ROLE / ITEM)
        about = (item.folder / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("\nTo put them back, move them to this folder:\nJob search/Roles\n", about)
        self.assertNotIn("the role's folder", about)
        self.look_twice()
        self.assertFalse(item.folder.exists())  # it goes after its days there, as any other

    def test_what_is_said_for_the_log_gives_the_day_it_goes(self) -> None:
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [self.document()])
        self.assertEqual(item.until, "They go for good after 22 January 2027")
        self.assertEqual(binned.where(self.cfg, item.folder), f"Job search/.bin/{ROLE}/{ITEM}")

    def test_with_keep_binned_days_at_0_it_says_that_they_stay(self) -> None:
        self.cfg["keep_binned_days"] = 0
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [self.document()])
        self.assertEqual(item.until, "They stay there until you delete them")
        about = (item.folder / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("They stay here until you delete them, as keep_binned_days in config.toml is 0.", about)

    def test_more_days_than_a_calendar_holds_are_said_as_a_number(self) -> None:
        self.cfg["keep_binned_days"] = 10**9
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [self.document()])
        self.assertEqual(item.until, "They go for good after 1000000000 days")
        self.look_twice()
        self.assertTrue(item.folder.is_dir())

    def test_documents_in_a_folder_of_their_own_have_the_bin_there(self) -> None:
        apps = self.root.parent.parent / "Applications"
        self.docs = apps / ROLE
        self.docs.mkdir(parents=True)
        self.cfg["apps_dir"] = apps
        item = self.put()
        self.assertEqual(item, apps / ".bin" / ROLE / ITEM)
        self.assertFalse(self.bin.exists())
        self.assertIn(ui.short(apps / ROLE), (item / binned.ABOUT).read_text(encoding="utf-8"))

    def test_a_note_that_keeps_what_you_wrote_goes_as_a_copy(self) -> None:
        note = self.document("Company.md", "Their mission, and my own words")
        item = binned.put(self.cfg, self.docs, binned.RESEARCH, WHY, [note], copies=True).folder
        self.assertEqual(self.tree(item), ["About this.txt", "Company.md"])
        self.assertEqual((item / "Company.md").read_bytes(), note.read_bytes())
        self.assertIn("rolecrawl put these copies in the bin", (item / binned.ABOUT).read_text(encoding="utf-8"))

    def test_a_copy_that_a_full_disk_stops_leaves_the_notes_and_no_part_of_a_copy(self) -> None:
        notes = [self.document("Company.md", "a"), self.document("Application.md", "b")]
        real = shutil.copyfile

        def full(src: Path, dst: Path) -> Path:
            if src.name == "Application.md":
                dst.write_bytes(b"")
                raise OSError(errno.ENOSPC, "No space left on device")
            return Path(real(src, dst))

        with (
            mock.patch.object(shutil, "copyfile", full),
            self.assertRaisesRegex(binned.BinError, "The disk is full"),
        ):
            binned.put(self.cfg, self.docs, binned.RESEARCH, WHY, notes, copies=True)
        self.assertEqual([p.read_text(encoding="utf-8") for p in notes], ["a", "b"])
        self.assertEqual(self.tree(), [])

    def test_two_things_binned_in_the_same_second_get_a_folder_each(self) -> None:
        first, second, third = self.put("a.html"), self.put("a.html"), self.put("a.html")
        self.assertEqual([p.name for p in (first, second, third)], [ITEM, f"{ITEM} 2", f"{ITEM} 3"])
        self.look_twice()
        self.assertEqual(self.tree(), [])

    def test_two_programs_binning_at_once_never_share_a_folder_or_lose_a_file(self) -> None:
        old = [self.document(f"{n}.html", str(n)) for n in range(8)]
        made: list[Path] = []
        ready = threading.Barrier(len(old))

        def put(p: Path) -> None:
            ready.wait(PATIENCE)
            made.append(binned.put(self.cfg, self.docs, WHAT, WHY, [p]).folder)

        threads = [threading.Thread(target=put, args=(p,)) for p in old]
        for t in threads:
            t.start()
        for t in threads:
            t.join(PATIENCE)
        self.assertEqual(len(set(made)), 8)
        self.assertEqual(sorted(p.name for p in self.bin.rglob("*.html")), [f"{n}.html" for n in range(8)])

    def test_the_bin_emptied_between_its_folders_being_made_is_made_again(self) -> None:
        real, taken = Path.mkdir, [False]

        def mkdir(path: Path, *args: Any, **kwargs: Any) -> None:
            if path.name.startswith("2026-") and not taken[0]:
                taken[0] = True
                path.parent.rmdir()  # empty() took the role's empty folder in between
            real(path, *args, **kwargs)

        with mock.patch.object(Path, "mkdir", mkdir):
            self.assertEqual(self.put(), self.bin / ROLE / ITEM)

    def test_a_file_called_about_this_or_two_of_one_name_are_never_written_over(self) -> None:
        notes = self.docs / "notes"
        notes.mkdir()
        files.write_text(notes / "Alex.html", "another")
        old = [self.document("about THIS.txt", "yours"), self.document("Alex.html", "one"), notes / "Alex.html"]
        item = binned.put(self.cfg, self.docs, WHAT, WHY, old).folder
        self.assertEqual(self.tree(item), sorted(["About this.txt", "about THIS 2.txt", "Alex.html", "Alex 2.html"]))
        self.assertEqual((item / "about THIS 2.txt").read_text(encoding="utf-8"), "yours")
        self.assertEqual((item / "Alex 2.html").read_text(encoding="utf-8"), "another")

    @posix_only("Windows refuses a line break in a name")
    def test_a_name_with_a_line_break_cannot_add_a_name_to_the_list(self) -> None:
        item = self.put("a\n- mine.html")
        self.assertNotIn("- mine.html", (item / binned.ABOUT).read_text(encoding="utf-8").split("\n"))
        files.write_text(item / "mine.html", "yours")
        self.look_twice()
        self.assertEqual(self.tree(item), ["mine.html"])

    def test_names_windows_refuses_are_made_safe_in_the_folders_name(self) -> None:
        item = binned.put(self.cfg, self.docs, "CV: draft?", WHY, [self.document()]).folder
        self.assertEqual(item.name, "2026-12-23-193500 CV draft")

    def test_a_path_too_long_for_windows_stops_before_anything_is_made(self) -> None:
        old = self.document()

        def too_long(path: Path, _move: str) -> str | None:
            return "too long" if path.name == old.name else None

        with mock.patch.object(files, "too_long", side_effect=too_long), self.assertRaises(files.PathTooLong):
            binned.put(self.cfg, self.docs, WHAT, WHY, [old])
        self.assertTrue(old.exists())
        self.assertFalse(self.bin.exists())

    def test_another_disk_is_copied_to_and_the_first_file_goes_after(self) -> None:
        old = self.document(text="on another disk")
        with mock.patch.object(files, "replace", side_effect=OSError(errno.EXDEV, os.strerror(errno.EXDEV))):
            item = binned.put(self.cfg, self.docs, WHAT, WHY, [old]).folder
        self.assertEqual((item / old.name).read_text(encoding="utf-8"), "on another disk")
        self.assertFalse(old.exists())


class PuttingThatFails(BinCase):
    """Every file is where it was, and nothing is left in the bin."""

    def refused(self, *old: Path) -> str:
        before = {p: p.read_bytes() for p in old}
        with self.assertRaises(binned.BinError) as stop:
            binned.put(self.cfg, self.docs, WHAT, WHY, list(old))
        self.assertEqual({p: p.read_bytes() for p in old}, before)
        self.assertEqual(self.tree() if self.bin.is_dir() and not self.bin.is_symlink() else [], [])
        return str(stop.exception)

    def second_move_fails(self, e: OSError) -> Any:
        """files.replace, letting the first file through and failing at the second."""
        real, moved = files.replace, [0]

        def replace(src: Path, dst: Path) -> None:
            moved[0] += 1
            if moved[0] == 2:
                raise e
            real(src, dst)

        return mock.patch.object(files, "replace", side_effect=replace)

    def test_a_file_held_open_puts_back_the_ones_already_moved(self) -> None:
        a, b = self.document("a.html"), self.document("b.pdf")
        held = PermissionError(13, "The process cannot access the file", str(b))
        with self.second_move_fails(held), mock.patch.object(files, "held_here", return_value=True):
            said = self.refused(a, b)
        self.assertEqual(said, "b.pdf is open in another program, so the files stayed where they were. Close it first.")

    def test_a_file_held_for_a_moment_is_waited_for(self) -> None:
        old = self.document()
        with held_files(2) as clock:
            item = binned.put(self.cfg, self.docs, WHAT, WHY, [old]).folder
        self.assertEqual(clock.slept, [files.REPLACE_POLL] * 2)
        self.assertTrue((item / old.name).is_file())

    def test_a_full_disk_puts_back_what_had_moved(self) -> None:
        a, b = self.document("a.html"), self.document("b.pdf")
        with self.second_move_fails(OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))):
            said = self.refused(a, b)
        self.assertEqual(said, "The disk is full, so the files stayed where they were. Free some space first.")

    def test_a_disk_too_full_for_about_this_moves_nothing(self) -> None:
        full = OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        with mock.patch.object(files, "write_text", side_effect=full):
            old = self.docs / "a.html"
            old.write_text("a CV", encoding="utf-8")
            self.assertIn("The disk is full", self.refused(old))

    def test_a_full_disk_while_copying_from_another_leaves_the_first_file_whole(self) -> None:
        old = self.document(text="whole")

        def cut_short(_src: Path, dst: Path) -> None:
            dst.write_text("wh", encoding="utf-8")
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

        other_disk = OSError(errno.EXDEV, os.strerror(errno.EXDEV))
        with (
            mock.patch.object(files, "replace", side_effect=other_disk),
            mock.patch.object(shutil, "copy2", side_effect=cut_short),
        ):
            self.assertIn("The disk is full", self.refused(old))

    @posix_only("the mode of a folder stops a write there")
    def test_a_folder_you_may_not_write_in_says_so(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root may write anywhere")
        old = self.document()
        self.root.chmod(0o500)
        self.addCleanup(self.root.chmod, 0o700)
        said = self.refused(old)
        self.assertIn("Permission denied", said)
        self.assertNotIn("open in another program", said)

    def test_a_file_that_cannot_be_moved_back_stays_explained_and_is_named(self) -> None:
        a, b = self.document("a.html"), self.document("b.pdf")
        real = files.replace

        def replace(src: Path, dst: Path) -> None:
            if src == b:
                raise OSError(errno.EIO, os.strerror(errno.EIO))
            real(src, dst)
            if src == a:
                files.write_text(a, "made by another program at this moment")

        with (
            mock.patch.object(files, "replace", side_effect=replace),
            self.assertLogs("bin", "WARNING"),
            self.assertRaises(binned.BinError) as stop,
        ):
            binned.put(self.cfg, self.docs, WHAT, WHY, [a, b])
        item = self.bin / ROLE / ITEM
        self.assertIn(f"a.html is in {ui.short(item)} now", str(stop.exception))
        self.assertEqual((item / "a.html").read_text(encoding="utf-8"), "a CV")
        self.assertEqual(a.read_text(encoding="utf-8"), "made by another program at this moment")
        self.assertTrue(b.exists() and (item / binned.ABOUT).exists())

    def test_ctrl_c_puts_back_what_had_moved(self) -> None:
        a, b = self.document("a.html"), self.document("b.pdf")
        real = files.replace

        def replace(src: Path, dst: Path) -> None:
            real(src, dst)
            if src == b:
                raise KeyboardInterrupt

        with mock.patch.object(files, "replace", side_effect=replace), self.assertRaises(KeyboardInterrupt):
            binned.put(self.cfg, self.docs, WHAT, WHY, [a, b])
        self.assertTrue(a.exists() and b.exists())
        self.assertEqual(self.tree(), [])

    def test_a_stop_in_the_middle_leaves_every_file_whole_and_explained(self) -> None:
        """What a power cut or a kill leaves: nothing gets to put the files back."""
        a, b = self.document("a.html"), self.document("b.pdf")

        class PowerCut(BaseException):
            pass

        with (
            self.second_move_fails(PowerCut()),  # type: ignore[arg-type]  # raised as any other
            mock.patch.object(binned, "_put_back", return_value=""),
            mock.patch.object(Path, "unlink", side_effect=PowerCut),
            self.assertRaises(PowerCut),
        ):
            binned.put(self.cfg, self.docs, WHAT, WHY, [a, b])
        item = self.bin / ROLE / ITEM
        self.assertEqual(self.tree(item), ["About this.txt", "a.html"])
        self.assertTrue(b.exists())
        self.assertIn("- a.html\n- b.pdf\n", (item / binned.ABOUT).read_text(encoding="utf-8"))

    def test_a_link_in_place_of_the_bin_or_a_roles_folder_is_never_moved_through(self) -> None:
        elsewhere = self.root / "Elsewhere"
        elsewhere.mkdir()
        old = self.document()
        for link in (self.bin, self.bin / ROLE):
            with self.subTest(link.name):
                link.parent.mkdir(exist_ok=True)
                try:
                    link.symlink_to(elsewhere, target_is_directory=True)
                except OSError as e:  # Windows without Developer Mode
                    self.skipTest(f"no links here: {e}")
                with self.assertRaises(binned.BinError) as stop:
                    binned.put(self.cfg, self.docs, WHAT, WHY, [old])
                self.assertIn("is a link or a file", str(stop.exception))
                self.assertTrue(old.exists())
                self.assertEqual(list(elsewhere.iterdir()), [])
                link.unlink()

    def test_a_file_in_place_of_the_bin_stops_it_and_stays(self) -> None:
        files.write_text(self.bin, "yours")
        self.assertIn("is a link or a file", self.refused(self.document()))
        self.assertEqual(self.bin.read_text(encoding="utf-8"), "yours")


class Emptying(BinCase):
    """What goes for good, and when."""

    def test_it_stays_for_the_30_days_and_goes_at_the_next_look(self) -> None:
        self.put()
        whole = self.tree()
        self.look("2027-01-21")
        self.look(LAST_DAY)
        self.assertEqual(self.tree(), whole)
        with self.assertLogs("bin", "INFO") as logs:
            self.look("2027-01-23")
        self.assertEqual(self.tree(), [])
        self.assertEqual(
            logs.output, [f"INFO:bin:deleted for good from the bin: {ROLE}/{ITEM}, there since 2026-12-23"]
        )

    def test_the_role_and_its_notes_are_never_touched(self) -> None:
        self.put()
        files.write_text(self.docs / "Index.md", "yours")
        self.document("Alex Example - Acme.html", "the new draft")
        self.look_twice()
        self.assertEqual(sorted(p.name for p in self.docs.iterdir()), ["Alex Example - Acme.html", "Index.md"])

    def test_the_files_own_times_never_count(self) -> None:
        item = self.put()
        for p in item.iterdir():
            os.utime(p, (0, 0))  # as a copy or a sync can leave them
        self.look_twice("2027-01-20")
        self.assertTrue(item.is_dir())
        for p in item.iterdir():
            os.utime(p, (4_000_000_000, 4_000_000_000))
        self.look_twice()
        self.assertFalse(item.exists())

    def test_it_looks_once_a_day_whoever_asks(self) -> None:
        item = self.put()
        self.cfg["keep_binned_days"] = 400
        self.look_twice(LAST_DAY)
        self.cfg["keep_binned_days"] = 7
        self.look("2027-01-23")
        self.assertTrue(item.is_dir())
        self.look("2027-01-24")
        self.assertFalse(item.exists())

    def test_keep_binned_days_is_what_counts_on_the_day(self) -> None:
        for days, goes in ((0, False), (7, True), (400, False), (1, True)):
            with self.subTest(days):
                self.cfg["keep_binned_days"] = days
                self.clock = datetime.fromisoformat(BINNED)
                item = self.put()
                self.look_twice()
                self.assertEqual(item.exists(), not goes)
                shutil.rmtree(self.bin, ignore_errors=True)
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)

    def test_a_number_of_days_that_is_none_deletes_nothing(self) -> None:
        item = self.put()
        none_of_these: list[Any] = [-1, True, 1.5, "30", None, []]
        for wrong in none_of_these:
            with self.subTest(wrong):
                self.cfg["keep_binned_days"] = wrong
                self.look_twice()
                self.assertTrue(item.is_dir())
        del self.cfg["keep_binned_days"]
        self.look_twice()
        self.assertTrue(item.is_dir())

    def test_an_item_of_a_role_archived_renamed_or_gone_since_still_goes(self) -> None:
        item = self.put()
        files.write_text(self.docs / "Index.md", index_note(heading="Acme", status=' "Not applying"'))
        self.document("Alex Example - Acme.html", "kept")
        archived = roles.archive(self.cfg, self.docs)
        self.look_twice()
        self.assertFalse(item.exists())
        self.assertEqual(sorted(p.name for p in archived.iterdir()), ["Alex Example - Acme.html", "Index.md"])

    def test_one_item_that_cannot_be_deleted_stops_no_other_and_is_tried_the_next_day(self) -> None:
        held = self.put("held.pdf", "other.html")
        self.clock += timedelta(seconds=1)
        self.put("free.html")
        real = Path.unlink

        def unlink(path: Path, missing_ok: bool = False) -> None:
            if path.name == "held.pdf":
                raise PermissionError(13, "The process cannot access the file", str(path))
            real(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", unlink), self.assertLogs("bin", "WARNING") as logs:
            self.look_twice()
        self.assertEqual(
            self.tree(), [ROLE, f"{ROLE}/{ITEM}", f"{ROLE}/{ITEM}/About this.txt", f"{ROLE}/{ITEM}/held.pdf"]
        )
        self.assertEqual(len(logs.output), 1)
        self.assertIn("held.pdf", logs.output[0])
        self.look("2027-06-03")
        self.assertFalse(held.exists())

    def test_files_another_program_deleted_at_that_moment_are_no_error(self) -> None:
        self.put()
        real = Path.unlink

        def unlink(path: Path, missing_ok: bool = False) -> None:
            real(path)  # the other program's, a moment before
            real(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", unlink), self.assertNoLogs("bin", "WARNING"):
            self.look_twice()
        self.assertEqual(self.tree(), [])

    def test_no_bin_yet_is_no_error_and_writes_nothing(self) -> None:
        self.look_twice()
        self.assertFalse(self.bin.exists())
        self.assertEqual(list(self.state.iterdir()), [])

    def test_a_busy_lock_or_a_full_disk_deletes_nothing_and_never_stops_the_caller(self) -> None:
        item = self.put()
        self.look("2027-06-01")
        for e in (saved_files.StateBusyError("busy"), OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))):
            with (
                self.subTest(e),
                mock.patch.object(saved_files, "update_state", side_effect=e),
                self.assertLogs("bin", "WARNING"),
            ):
                self.look("2027-06-02")
                self.assertTrue(item.is_dir())


class NeverDeleted(BinCase):
    """In doubt, it is kept."""

    def assert_kept(self, *paths: Path) -> None:
        self.look_twice()
        self.look_twice("2028-01-01")
        for p in paths:
            self.assertTrue(p.exists(), p)

    def test_a_folder_you_made(self) -> None:
        mine = self.bin / ROLE / "Mine"
        dated = self.bin / ROLE / "2026-01-01-120000 mine"
        top = self.bin / "2026-01-01-120000 at the top"
        for folder in (mine, dated, top):
            folder.mkdir(parents=True)
            files.write_text(folder / "CV.html", "yours")
        files.write_text(self.bin / "notes.txt", "yours")
        files.write_text(self.bin / ROLE / "notes.txt", "yours")
        self.assert_kept(
            *(f / "CV.html" for f in (mine, dated, top)), self.bin / "notes.txt", self.bin / ROLE / "notes.txt"
        )

    def test_an_item_with_no_about_this(self) -> None:
        item = self.put()
        (item / binned.ABOUT).unlink()
        self.assert_kept(item / "Alex Example - Acme.html")

    def test_an_item_whose_about_this_is_cut_short_damaged_or_another_ones(self) -> None:
        whole = (self.put("a.html") / binned.ABOUT).read_text(encoding="utf-8")
        wrong: dict[str, bytes] = {
            "empty": b"",
            "cut": whole[: whole.index("\nFolder:")].encode(),
            "not text": b"\xff\xfe\x00",
            "another's": whole.replace("193500", "193501").encode(),
        }
        for name, text in wrong.items():
            with self.subTest(name):
                self.clock = datetime.fromisoformat(BINNED)
                shutil.rmtree(self.bin)
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)
                item = self.put("a.html")
                (item / binned.ABOUT).write_bytes(text)
                self.assert_kept(item / "a.html")

    def test_an_item_you_renamed_or_moved(self) -> None:
        new_names = (
            f"{ROLE}/2026-12-23-193500 the good one",
            f"{ROLE}/2020-01-01-000000 {WHAT}",
            f"{ROLE}/Keep",
            f"Another role/{ITEM}",
        )
        for name in new_names:
            with self.subTest(name):
                self.clock = datetime.fromisoformat(BINNED)
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)
                target = self.bin / name
                target.parent.mkdir(parents=True, exist_ok=True)
                self.put("a.html").rename(target)
                self.assert_kept(target / "a.html", target / binned.ABOUT)

    def test_a_roles_folder_you_renamed(self) -> None:
        self.put("a.html")
        (self.bin / ROLE).rename(self.bin / "Kept")
        self.assert_kept(self.bin / "Kept" / ITEM / "a.html")

    def test_a_file_or_folder_you_added_to_an_item(self) -> None:
        item = self.put("a.html")
        files.write_text(item / "mine.txt", "yours")
        (item / "Folder").mkdir()
        files.write_text(item / "Folder" / "a.html", "yours")
        self.assert_kept(item / "mine.txt", item / "Folder" / "a.html")
        self.assertEqual(self.tree(item), ["Folder", "Folder/a.html", "mine.txt"])

    def test_a_folder_in_place_of_a_listed_file(self) -> None:
        item = self.put("a.html")
        (item / "a.html").unlink()
        (item / "a.html").mkdir()
        files.write_text(item / "a.html" / "mine.txt", "yours")
        self.assert_kept(item / "a.html" / "mine.txt")

    def test_a_date_in_the_future(self) -> None:
        self.clock = datetime.fromisoformat("2099-01-01 00:00:00")
        self.assert_kept(self.put() / "Alex Example - Acme.html")

    def test_a_date_that_is_no_date(self) -> None:
        for stamp in ("2026-13-01-120000", "2026-02-30-120000", "2026-12-23-256000", "2026-12-23", "٢٠٢٦-12-23-193500"):
            with self.subTest(stamp):
                item = self.bin / ROLE / f"{stamp} {WHAT}"
                item.mkdir(parents=True)
                files.write_text(item / binned.ABOUT, f"Files:\n- a.html\n\nFolder: {ROLE}/{item.name}\n")
                files.write_text(item / "a.html", "a CV")
                self.assert_kept(item / "a.html")

    def test_what_a_link_leads_to(self) -> None:
        """A link in place of the bin, of a role's folder, of an item, or of a file in one."""
        real = self.root / "Elsewhere"
        for swap in (".bin", ROLE, ITEM, "a.html", binned.ABOUT):
            with self.subTest(swap):
                self.clock = datetime.fromisoformat(BINNED)
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)
                item = self.put("a.html")
                place = next(p for p in (item / "a.html", item / binned.ABOUT, item, *item.parents) if p.name == swap)
                place.rename(real)
                try:
                    place.symlink_to(real, target_is_directory=real.is_dir())
                except OSError as e:  # Windows without Developer Mode
                    self.skipTest(f"no links here: {e}")
                before = [real.read_bytes()] if real.is_file() else self.tree(real)
                self.look_twice()
                self.assertEqual([real.read_bytes()] if real.is_file() else self.tree(real), before)
                self.assertTrue(place.is_symlink())
                place.unlink()
                shutil.rmtree(real) if real.is_dir() else real.unlink()
                shutil.rmtree(self.bin, ignore_errors=True)

    @windows_only("a junction is a kind of link only Windows has")
    def test_what_a_junction_leads_to(self) -> None:
        create = importlib.import_module("_winapi").CreateJunction
        real = self.root / "Elsewhere"
        for swap in (".bin", ROLE, ITEM):
            with self.subTest(swap):
                self.clock = datetime.fromisoformat(BINNED)
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)
                item = self.put("a.html")
                place = next(p for p in (item, *item.parents) if p.name == swap)
                place.rename(real)
                create(str(real), str(place))
                before = self.tree(real)
                self.look_twice()
                self.assertEqual(self.tree(real), before)
                if swap != ITEM:
                    with self.assertRaises(binned.BinError):
                        self.put("b.html")
                place.rmdir()  # the junction alone
                shutil.rmtree(real)
                shutil.rmtree(self.bin, ignore_errors=True)

    @posix_only("the mode of a folder stops a deletion there")
    def test_a_folder_you_may_not_write_in(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root may delete anywhere")
        item = self.put("a.html")
        item.chmod(0o500)
        self.addCleanup(item.chmod, 0o700)
        with self.assertLogs("bin", "WARNING"):
            self.look_twice()
        self.assertTrue((item / "a.html").exists() and (item / binned.ABOUT).exists())

    def test_what_is_only_in_the_cloud_is_neither_read_nor_downloaded(self) -> None:
        item = self.put("a.html", "b.pdf")
        cloud = {item / binned.ABOUT}
        with only_in_cloud(cloud) as read:
            self.look_twice()
            self.assertEqual(read.count(item / binned.ABOUT), 0)
            self.assertTrue((item / "a.html").exists() and (item / "b.pdf").exists())
            cloud.clear()
            cloud.add(item / "b.pdf")
            with self.assertLogs("bin", "WARNING") as logs:
                self.look("2027-06-05")
            self.assertIn(f"{ROLE}/{item.name}/b.pdf is only in the cloud", logs.output[0])
            self.assertEqual(self.tree(item), ["About this.txt", "b.pdf"])
            cloud.clear()
            self.look("2027-06-06")
        self.assertFalse(item.exists())


class TheClock(BinCase):
    """A computer whose clock is wrong deletes nothing early."""

    def test_the_first_look_ever_deletes_nothing(self) -> None:
        item = self.put()
        self.look("2036-01-01")
        self.assertTrue(item.is_dir())

    def test_a_clock_that_jumps_ahead_for_a_day_deletes_nothing(self) -> None:
        item = self.put()
        self.look("2026-12-24")
        self.look("2036-01-01")
        self.look("2036-01-01")
        self.look("2026-12-25")
        self.look("2026-12-26")
        self.assertTrue(item.is_dir())
        self.look_twice(LAST_DAY)
        self.assertFalse(item.exists())

    def test_weeks_without_a_look_only_put_it_off_until_the_one_after(self) -> None:
        item = self.put()
        self.look("2026-12-24")
        self.look("2027-03-01")
        self.assertTrue(item.is_dir())
        self.look("2027-03-08")
        self.assertFalse(item.exists())

    def test_what_is_binned_while_the_clock_is_behind_the_files_is_never_deleted_by_itself(self) -> None:
        old = self.document()
        self.clock = datetime.fromisoformat("2020-01-01 00:00:10")  # a battery that ran out
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [old])
        self.assertEqual(item.until, "They stay there until you delete them, as this computer's clock looked wrong")
        about = (item.folder / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("this computer's clock looked wrong", about)
        self.assertNotIn("Folder:", about)
        self.look_twice()
        self.assertTrue((item.folder / old.name).is_file())

    def test_what_is_binned_while_the_clock_is_behind_the_last_look_is_never_deleted_by_itself(self) -> None:
        self.put("first.html")
        self.look("2026-12-24")
        self.clock = datetime.fromisoformat("2020-01-01 00:00:10")
        old = self.document()  # written with the wrong clock too
        item = binned.put(self.cfg, self.docs, WHAT, WHY, [old])
        self.look_twice()
        self.assertTrue((item.folder / old.name).is_file())

    def test_a_damaged_record_of_the_last_look_is_started_again_and_deletes_nothing(self) -> None:
        item = self.put()
        for damaged in ("{", "[]", '{"looked": 5}', '{"looked": "2026-99-99"}', '"2026-12-01"', "null"):
            with self.subTest(damaged):
                files.write_text(saved_files.saved(binned.LOOKS), damaged)
                self.look("2027-06-01")
                self.assertTrue(item.is_dir())
                saved_files.saved(binned.LOOKS).unlink(missing_ok=True)
        files.write_text(saved_files.saved(binned.LOOKS), "{")
        self.look("2027-06-01")
        self.look_twice("2027-06-02")
        self.assertFalse(item.exists())


class RolesYouAppliedFor(BinCase):
    """Their documents are never binned."""

    DRAFTING = index_note(heading="x", status=' "Drafting"')

    def sent(self, role: str = ROLE, index: str = DRAFTING) -> bool:
        return binned.was_sent(self.cfg, role, index)

    def test_a_status_from_applied_on_a_date_or_the_mark_says_so(self) -> None:
        for status in ("Applied", "Interviewing", "Offer", "Rejected"):
            self.assertTrue(self.sent(index=index_note(heading="x", status=f' "{status}"')), status)
        self.assertTrue(self.sent(index=index_note(heading="x", status=' "Drafting"', applied=" 2026-12-10")))
        self.assertFalse(self.sent())
        binned.mark(self.cfg, ROLE)
        self.assertTrue(self.sent())
        self.assertFalse(self.sent("Another"))

    def test_the_mark_says_what_it_does_and_is_written_once(self) -> None:
        binned.mark(self.cfg, ROLE)
        path = self.docs / ".applied"
        text = path.read_text(encoding="utf-8")
        self.assertIn("You may have applied for this role, so the employer may have its CV and cover letter.", text)
        self.assertIn("never puts them in its bin while this file is here", text)
        self.assertIn("delete this file", text)
        files.write_text(path, "a line of your own")
        binned.mark(self.cfg, ROLE)
        self.assertEqual(path.read_text(encoding="utf-8"), "a line of your own")

    def test_the_mark_is_on_the_disk_when_marking_returns(self) -> None:
        held: list[str] = []
        path = self.docs / ".applied"
        with mock.patch.object(os, "fsync", side_effect=lambda _: held.append(files.read_text(path))):
            binned.mark(self.cfg, ROLE)
        self.assertEqual(held, [binned.MARKED])

    def test_one_that_a_full_disk_left_empty_counts_and_is_written_again(self) -> None:
        path = self.docs / ".applied"
        path.touch()
        self.assertTrue(self.sent())
        binned.mark(self.cfg, ROLE)
        self.assertEqual(path.read_text(encoding="utf-8"), binned.MARKED)

    def test_with_the_documents_folder_away_or_refused_the_mark_goes_beside_the_roles_notes(self) -> None:
        self.cfg["apps_dir"] = self.root / "Documents"
        binned.mark(self.cfg, ROLE)
        self.assertFalse((self.root / "Documents").exists())
        self.assertTrue((self.docs / ".applied").exists())
        (self.docs / ".applied").unlink()
        theirs = self.root / "Documents" / ROLE
        theirs.mkdir(parents=True)
        with self.refusing(theirs):
            binned.mark(self.cfg, ROLE)
        self.assertEqual([(home / ".applied").exists() for home in (theirs, self.docs)], [False, True])
        self.assertTrue(self.sent())

    def test_only_when_neither_folder_can_be_written_to_has_marking_failed(self) -> None:
        self.cfg["apps_dir"] = self.root / "Documents"
        (self.root / "Documents" / ROLE).mkdir(parents=True)
        with self.refusing(self.root / "Documents" / ROLE, self.docs), self.assertRaises(PermissionError):
            binned.mark(self.cfg, ROLE)
        binned.mark(self.cfg, "Another")  # its folder was moved or renamed meanwhile: nothing is made again
        self.assertFalse((self.root / "Roles" / "Another").exists())

    def refusing(self, *homes: Path) -> Any:
        """No file can be written in these folders."""
        real = files.write_text

        def write_text(path: Path, text: str, flush: bool = False) -> None:
            if path.parent in homes:
                raise PermissionError(13, "Permission denied", str(path))
            real(path, text, flush)

        return mock.patch.object(files, "write_text", write_text)

    def test_a_mark_the_watcher_still_owes_counts_and_a_damaged_list_of_them_stops_nothing(self) -> None:
        self.addCleanup(saved_files.saved("watch.json").unlink, missing_ok=True)
        saved_files.save_state("watch.json", {"unmarked": [ROLE, 3]})
        self.assertEqual(binned.unmarked(), {ROLE})
        self.assertTrue(self.sent())
        self.assertFalse(self.sent("Another"))
        for damage in ("", "{", "null", "[]", '{"unmarked": 3}', '{"unmarked": {"a": 1}}'):
            files.write_text(saved_files.saved("watch.json"), damage)
            self.assertEqual(binned.unmarked(), set(), damage)
            self.assertFalse(self.sent(), damage)
        with mock.patch.object(saved_files, "load_state", side_effect=PermissionError(13, "Permission denied")):
            self.assertTrue(self.sent())

    def test_a_restored_role_is_marked_before_it_leaves_archive_or_stays_there(self) -> None:
        files.write_text(self.docs / "Index.md", index_note(heading="x", status=' "Not applying"'))
        archived = roles.archive(self.cfg, self.docs)
        before = (archived / "Index.md").read_bytes()
        with self.refusing(archived), self.assertRaises(SystemExit) as stop:
            restore.restore(self.cfg, ROLE)
        self.assertIn(f"Archive/{ROLE}/.applied could not be written: Permission denied.", str(stop.exception))
        self.assertIn("so the role was not restored", str(stop.exception))
        self.assertEqual((archived / "Index.md").read_bytes(), before)
        restore.restore(self.cfg, ROLE)
        self.assertTrue(self.sent())

    def test_a_second_role_of_a_name_leaves_archive_with_the_documents_of_the_first_marked(self) -> None:
        """Archived with a date after its name, it had its documents in the folder a new role of the name will have."""
        self.cfg["apps_dir"] = self.root / "Documents"
        theirs = self.cfg["apps_dir"] / ROLE
        theirs.mkdir(parents=True)
        archived = self.root / "Archive" / f"{ROLE} (2026-11-02)"
        archived.mkdir(parents=True)
        files.write_text(archived / "Index.md", index_note(heading="x", status=' "Not applying"'))
        restore.restore(self.cfg, archived.name)
        self.assertTrue(self.sent())
        self.assertTrue(self.sent(archived.name))

    def test_with_documents_beside_the_notes_a_restored_role_marks_no_other(self) -> None:
        archived = self.root / "Archive" / f"{ROLE} (2026-11-02)"
        archived.mkdir(parents=True)
        files.write_text(archived / "Index.md", index_note(heading="x", status=' "Not applying"'))
        restore.restore(self.cfg, archived.name)
        self.assertTrue(self.sent(archived.name))
        self.assertFalse(self.sent())

    def test_a_role_in_applied_as_a_list_of_one_counts_as_sent(self) -> None:
        self.assertTrue(binned.was_sent(self.cfg, "Acme, Engineer", "---\nstatus:\n  - Applied\n---\n"))

    def test_the_mark_moves_with_the_folder_to_archive_and_back(self) -> None:
        files.write_text(self.docs / "Index.md", index_note(heading="x", status=' "Not applying"'))
        binned.mark(self.cfg, ROLE)
        archived = roles.archive(self.cfg, self.docs)
        self.assertTrue((archived / ".applied").exists())
        self.assertFalse(self.docs.exists())
        restore.restore(self.cfg, ROLE)
        self.assertTrue(self.sent())

    def test_the_mark_from_before_documents_dir_was_set_still_counts(self) -> None:
        binned.mark(self.cfg, ROLE)
        self.cfg["apps_dir"] = self.root / "Documents"
        self.assertTrue(self.sent())

    def test_a_role_of_the_same_name_in_archive_may_have_been_applied_for(self) -> None:
        for name, same in (
            (ROLE, True),
            (ROLE.upper(), True),
            (f"{ROLE} (2026-11-02)", True),  # as roles.archive names a second one
            (f"{ROLE} two", False),
            ("Acme", False),
        ):
            with self.subTest(name):
                archived = self.root / "Archive" / name
                archived.mkdir(parents=True)
                self.assertEqual(self.sent(), same)
                archived.rmdir()

    def test_when_the_mark_or_archive_cannot_be_read_the_answer_is_yes(self) -> None:
        self.assertFalse(self.sent())
        (self.root / "Archive").mkdir()
        for method, at in (("stat", ".applied"), ("iterdir", "Archive")):
            real = getattr(Path, method)

            def refused(path: Path, *args: Any, real: Any = real, at: str = at, **kwargs: Any) -> Any:
                if path.name == at:
                    raise PermissionError(13, "Permission denied", str(path))
                return real(path, *args, **kwargs)

            with self.subTest(method), mock.patch.object(Path, method, refused):
                self.assertTrue(self.sent())

    def test_bin_json_holds_nothing_but_the_day(self) -> None:
        saved_files.save_state(binned.LOOKS, {"looked": "2026-12-22", "sent": [ROLE]})
        self.put()
        self.look("2026-12-24")
        self.assertEqual(saved_files.load_state(binned.LOOKS, {}), {"looked": "2026-12-24"})

    def test_the_mark_is_never_taken_for_a_document(self) -> None:
        self.document()
        binned.mark(self.cfg, ROLE)
        self.assertEqual([p.name for p in roles.document_files(self.cfg, ROLE)], ["Alex Example - Acme.html"])
        self.assertNotIn(".applied", roles.application_note(self.cfg, ROLE))

    def test_it_stays_beside_the_new_draft_when_the_old_one_is_kept(self) -> None:
        binned.mark(self.cfg, ROLE)
        binned.keep(self.cfg, self.docs, [self.document("a.html")])
        self.assertTrue(self.sent())

    def test_their_documents_go_to_a_folder_you_can_see_that_nothing_deletes(self) -> None:
        kept = binned.keep(self.cfg, self.docs, [self.document("a.html"), self.document("b.pdf")])
        self.assertEqual(kept.folder, self.docs / "Earlier documents" / "2026-12-23-193500")
        self.assertEqual(self.tree(kept.folder), ["a.html", "b.pdf"])
        self.assertEqual(kept.until, "They are never deleted")
        self.look_twice()
        self.assertEqual(self.tree(kept.folder), ["a.html", "b.pdf"])
        self.assertFalse(self.bin.exists())

    def test_one_that_cannot_be_moved_leaves_them_all_where_they_were(self) -> None:
        a = self.document("a.html")
        with (
            mock.patch.object(files, "replace", side_effect=PermissionError(13, "held", str(a))),
            mock.patch.object(files, "held_here", return_value=True),
            self.assertRaises(binned.BinError) as stop,
        ):
            binned.keep(self.cfg, self.docs, [a])
        self.assertEqual(
            str(stop.exception),
            "a.html is open in another program, so the files stayed where they were. Close it first.",
        )
        self.assertEqual([p.name for p in self.docs.rglob("*")], ["a.html"])


class WhatADraftWrote(BinCase):
    """Only what has a name a draft gives is taken for its work."""

    NAMES = ("Alex Example - Acme.html", "Alex Example - Cover letter (Acme).html")

    def test_a_page_with_a_drafts_name_and_its_pdf(self) -> None:
        ours = [self.document(n) for n in ("Alex Example - Acme.html", "Alex Example - Acme.pdf")]
        yours = [
            self.document(n)
            for n in (
                "Alex Example - Acme short version.html",
                "Alex Example - Acme short version.pdf",
                "Alex Example - Cover letter (Acme).pdf",  # with no page beside it
                "Alex Example - Acme.txt",
            )
        ]
        self.assertEqual(binned.drafts_among([*yours, *ours], self.NAMES), ours)

    def test_a_name_that_macos_spells_in_two_characters_is_the_same_name(self) -> None:
        name = unicodedata.normalize("NFD", "Zoë Example - Café.html")
        page = self.document(name)
        self.assertEqual(binned.drafts_among([page], ["Zoë Example - Café.html"]), [page])
        self.assertEqual(binned.drafts_among([page], [name]), [page])  # typed that way in config.toml

    def test_a_folder_or_a_link_with_a_drafts_name_is_not_a_draft_but_is_in_the_way(self) -> None:
        folder = self.docs / self.NAMES[0]
        folder.mkdir()
        self.assertEqual(binned.drafts_among([folder, self.document("Alex Example - Acme.pdf")], self.NAMES), [])
        self.assertEqual(binned.in_the_way([folder], self.NAMES), [folder])

    def test_a_name_that_differs_in_its_capitals_is_in_the_way(self) -> None:
        page = self.document("ALEX example - acme.html")
        self.assertEqual(binned.drafts_among([page], self.NAMES), [])
        self.assertEqual(binned.in_the_way([page], self.NAMES), [page])

    def test_a_held_file_stops_before_any_work_and_only_on_windows(self) -> None:
        page = self.document()
        with held_files(None), self.assertRaises(binned.BinError) as stop:
            binned.stop_if_held([page])
        self.assertIn("is open in another program", str(stop.exception))
        with held_files(None, windows=False):
            binned.stop_if_held([page])
        with (
            mock.patch.object(files, "held_here", return_value=True),
            mock.patch.object(files, "replace", side_effect=OSError(22, "Invalid argument")),
        ):
            binned.stop_if_held([page])  # the move itself says what is wrong
        self.assertEqual(page.read_text(encoding="utf-8"), "a CV")


class OldDrafts(BinCase):
    """What versions before the bin left in .earlier-drafts, moved by init."""

    def old_draft(self, stamp: str = "2026-10-03-101500", *names: str, home: Path | None = None) -> Path:
        folder = (home or self.docs) / ".earlier-drafts" / stamp
        folder.mkdir(parents=True)
        for name in names or ("Alex Example - Acme.html", "Alex Example - Acme.pdf"):
            self.write(folder / name, stamp)
        return folder

    def index(self, status: str = "Shortlisted", folder: Path | None = None) -> None:
        text = index_note(heading="Acme", company=' "Acme"', status=f' "{status}"')
        files.write_text((folder or self.docs) / "Index.md", text)

    def move_all(self) -> None:
        for old in binned.old_drafts(self.cfg):
            binned.take_in(self.cfg, old)

    def test_they_move_to_the_bin_and_their_30_days_start_that_day(self) -> None:
        self.index()
        self.old_draft()
        self.old_draft("2026-11-05-090000")
        self.move_all()
        self.assertFalse((self.docs / ".earlier-drafts").exists())
        self.assertEqual(sorted(p.name for p in (self.bin / ROLE).iterdir()), [ITEM, f"{ITEM} 2"])
        about = (self.bin / ROLE / ITEM / binned.ABOUT).read_text(encoding="utf-8")
        self.assertIn("This earlier draft was set aside on 3 October 2026", about)
        self.assertIn("after 22 January 2027", about)
        self.look_twice("2027-01-21")
        self.assertEqual(len(list((self.bin / ROLE).iterdir())), 2)
        self.look_twice(LAST_DAY)
        self.assertEqual(self.tree(), [])

    def test_until_then_they_stay(self) -> None:
        self.index()
        old = self.old_draft()
        self.look_twice()
        self.assertEqual(len(list(old.iterdir())), 2)

    def test_a_second_time_there_is_nothing_to_do(self) -> None:
        self.index()
        self.old_draft()
        self.move_all()
        before = self.tree()
        self.assertEqual(binned.old_drafts(self.cfg), [])
        self.move_all()
        self.assertEqual(self.tree(), before)

    def test_stopped_halfway_it_goes_on_where_it_was(self) -> None:
        self.index()
        self.old_draft()
        self.old_draft("2026-11-05-090000")
        first = binned.old_drafts(self.cfg)[0]
        binned.take_in(self.cfg, first)
        self.assertEqual(len(binned.old_drafts(self.cfg)), 1)
        self.move_all()
        self.assertEqual(len(list(self.bin.rglob("*.html"))), 2)
        self.assertFalse((self.docs / ".earlier-drafts").exists())

    def test_what_rolecrawl_did_not_put_there_stays(self) -> None:
        self.index()
        old = self.old_draft("2026-10-03-101500", "Alex Example - Acme.html", "Alex Example - Acme.pdf", "notes.txt")
        mine = self.docs / ".earlier-drafts" / "Mine"
        mine.mkdir()
        files.write_text(mine / "a.html", "yours")
        self.move_all()
        self.assertEqual(
            self.tree(self.docs / ".earlier-drafts"), [old.name, f"{old.name}/notes.txt", "Mine", "Mine/a.html"]
        )
        self.assertEqual(binned.old_drafts(self.cfg), [])

    def test_a_file_with_no_name_a_draft_gives_may_be_yours_so_it_goes_where_nothing_is_deleted(self) -> None:
        self.index()
        ours = ["Alex Example - Acme.html", "Alex Example - Acme.pdf"]
        yours = ["Alex Example - Acme short.html", "Alex Example - Acme short.pdf", "Alex Example - Portfolio.pdf"]
        self.old_draft("2026-10-03-101500", *ours, *yours)
        self.move_all()
        self.assertEqual(sorted(p.name for p in self.docs.glob("Earlier documents/*/*")), yours)
        self.assertEqual(sorted(p.name for p in self.bin.rglob("Alex*")), ours)

    def test_those_of_a_role_applied_for_archived_or_with_no_index_are_kept_in_sight(self) -> None:
        archived = self.root / "Archive" / "Beta, Engineer - UK"
        no_index = self.root / "Roles" / "Gamma, Engineer - UK"
        self.index("Applied")
        self.old_draft()
        for home in (archived, no_index):
            self.old_draft(home=home)
        self.index("Not applying", archived)
        self.move_all()
        self.assertFalse(self.bin.exists())
        for home in (self.docs, archived, no_index):
            with self.subTest(home.name):
                self.assertFalse((home / ".earlier-drafts").exists())
                self.assertEqual(  # by the date of the draft, not of the move
                    [p.parent.name for p in (home / "Earlier documents").rglob("*.html")], ["2026-10-03-101500"]
                )

    def test_an_archived_role_s_are_kept_whatever_role_of_its_name_is_on_the_board(self) -> None:
        archived = self.root / "Archive" / ROLE
        self.index()
        self.old_draft(home=archived)
        self.move_all()
        self.assertFalse(self.bin.exists())
        self.assertEqual(len(list(archived.glob("Earlier documents/*/*"))), 2)

    def test_those_of_a_role_with_the_mark_are_kept(self) -> None:
        self.index()
        self.old_draft()
        binned.mark(self.cfg, ROLE)
        self.move_all()
        self.assertFalse(self.bin.exists())
        self.assertEqual(len(list(self.docs.glob("Earlier documents/*/*"))), 2)

    def test_when_the_bin_refuses_its_part_the_other_part_is_told(self) -> None:
        self.index()
        old = self.old_draft("2026-10-03-101500", "Alex Example - Acme.html", "Alex Example - Portfolio.pdf")
        with mock.patch.object(binned, "put", side_effect=binned.BinError("no room")):
            taken = binned.take_in(self.cfg, old)
        self.assertEqual((taken.binned, taken.why), (None, "no room"))
        self.assertIsNotNone(taken.kept)
        self.assertEqual([p.name for p in old.iterdir()], ["Alex Example - Acme.html"])
        self.move_all()  # the next time
        self.assertEqual(len(list(self.bin.rglob("*.html"))), 1)

    def test_those_in_a_folder_of_their_own_are_found_by_their_roles_name(self) -> None:
        apps = self.root.parent.parent / "Applications"
        self.cfg["apps_dir"] = apps
        self.index()
        self.old_draft(home=apps / ROLE)
        self.move_all()
        self.assertEqual(len(list((apps / ".bin" / ROLE).rglob("*.html"))), 1)

    def test_a_link_in_place_of_the_folder_is_left(self) -> None:
        self.index()
        real = self.root / "Elsewhere"
        self.old_draft().parent.rename(real)
        try:
            (self.docs / ".earlier-drafts").symlink_to(real, target_is_directory=True)
        except OSError as e:  # Windows without Developer Mode
            self.skipTest(f"no links here: {e}")
        self.assertEqual(binned.old_drafts(self.cfg), [])


class TheSetting(unittest.TestCase):
    def test_a_wrong_number_of_days_stops_naming_the_setting(self) -> None:
        good = files.read_toml(Path(__file__).parent / "config.toml")
        for wrong in (-1, 1.5, "30", True):
            with self.subTest(wrong):
                found = settings.problems(good | {"keep_binned_days": wrong})
                self.assertEqual(len(found), 1)
                self.assertIn("keep_binned_days", str(found[0]))
        for fine in (0, 1, 30, 3650):
            self.assertEqual(settings.problems(good | {"keep_binned_days": fine}), [])

    def test_left_out_it_is_30(self) -> None:
        good = files.read_toml(Path(__file__).parent / "config.toml")
        self.assertEqual(
            settings.load({k: v for k, v in good.items() if k != "keep_binned_days"})["keep_binned_days"], 30
        )


if __name__ == "__main__":
    unittest.main()
