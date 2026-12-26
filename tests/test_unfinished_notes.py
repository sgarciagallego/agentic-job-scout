"""Tests for unfinished_notes.py: a note that a stopped program left cut is finished."""

from __future__ import annotations

import errno
import json
import os
import subprocess
import sys
import time
import unittest
from collections.abc import Callable
from unittest import mock

from rolecrawl import files, names, saved_files, ui, unfinished_notes

from .support import only_in_cloud, posix_only
from .test_vault_files import FULL, NEW, OLD, VaultWrites


class CutNotesAreFinished(VaultWrites):
    """finish_writes: what a killed program left, and what a person did since."""

    def test_a_note_left_empty_or_cut_short_is_whole_again(self) -> None:
        new, old = NEW.encode(), OLD.encode()
        for leaves in (
            b"",
            new[:1],
            new[:-1],
            new[: new.index("ë".encode()) + 1],
            new[:9] + b"\0" * 50,
            b"\0" * 9,
            old[:30],
        ):
            with self.subTest(leaves=leaves):
                files.write_text(self.note, OLD)
                self.cut(leaves)
                unfinished_notes.finish_writes()
                self.assertEqual(self.text(), NEW)
                self.assertEqual((self.saved(), self.kept()), ([], []))
        self.alert.assert_not_called()

    def test_a_program_really_killed_in_the_middle_of_a_write_loses_nothing(self) -> None:
        kill = (
            "import os, sys; from pathlib import Path; from rolecrawl import files, vault_files\n"
            "def write(path, text, flush=False): path.write_bytes(text.encode()[:12]); os._exit(9)\n"
            "files.write_text = write; vault_files.write_note(Path(sys.argv[1]), sys.stdin.buffer.read().decode())\n"
        )
        env = os.environ | {"PYTHONPATH": str(saved_files.ROOT / "src"), "XDG_STATE_HOME": str(self.tmp / "xdg")}
        done = subprocess.run([sys.executable, "-c", kill, str(self.note)], input=NEW.encode(), env=env, check=False)
        self.assertEqual((done.returncode, self.note.read_bytes()), (9, NEW.encode()[:12]))
        with mock.patch.object(saved_files, "STATE", self.tmp / "xdg" / "rolecrawl"):
            unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW)

    def test_a_note_that_is_whole_or_was_never_touched_is_left_alone(self) -> None:
        for text in (OLD, NEW):
            with self.subTest(text=text):
                files.write_text(self.note, OLD)
                self.cut(text.encode())
                os.utime(self.note, (1_000_000, 1_000_000))
                unfinished_notes.finish_writes()
                self.assertEqual((self.text(), self.note.stat().st_mtime), (text, 1_000_000))
                self.assertEqual((self.saved(), self.kept()), ([], []))

    def test_a_repair_that_is_cut_off_itself_is_finished_however_much_later(self) -> None:
        self.cut()
        later = time.time() + 30 * 24 * 3600
        for left in (NEW.encode()[:20], OLD.encode()[:20]):
            self.note.write_bytes(left)  # by the repair, which gives the note a new time
            os.utime(self.note, (later, later))
            with self.disk(left, KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
                unfinished_notes.finish_writes()
            os.utime(self.note, (later, later))
        unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved(), self.kept()), (NEW, [], []))
        self.alert.assert_not_called()

    def test_a_note_waits_while_only_the_mount_point_of_its_drive_is_there(self) -> None:
        (self.vault / "Job search" / "Roles").mkdir(parents=True)
        saved_files.save_state("seen.json", ["https://example.com/1"])  # a run has been in this vault
        self.cut(NEW.encode()[:9])
        drive = self.vault.rename(self.tmp / "drive")
        self.vault.mkdir()
        unfinished_notes.finish_writes()
        self.assertEqual((len(self.saved()), self.kept(), list(self.vault.iterdir())), (1, [], []))
        self.vault.rmdir()
        drive.rename(self.vault)
        unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved(), self.kept()), (NEW, [], []))
        self.alert.assert_not_called()

    def test_a_new_note_that_was_cut_short_is_whole(self) -> None:
        index = self.folder / "Index.md"
        self.cut(b"", index)
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(index), NEW)

    def test_a_new_note_that_is_not_there_is_kept_in_the_backups_and_never_made(self) -> None:
        index = self.folder / "Index.md"  # stopped before it was made, or deleted since: nothing tells which
        self.cut(b"", index)
        index.unlink()
        unfinished_notes.finish_writes()
        self.assertFalse(index.exists())
        self.told("not there now", note="Index")

    def test_a_note_that_cannot_be_read_is_one_line_that_names_it(self) -> None:
        self.cut()
        self.note.unlink()
        self.note.mkdir()
        unfinished_notes.finish_writes()
        (line,) = [x for x in self.log.output if "WARNING" in x]
        self.assertIn("Acme, Engineer - UK/Application.md was being written", line)
        self.assertNotIn("\n", line)
        self.assertEqual(len(self.saved()), 1)

    def told(self, *words: str, note: str = "Application") -> None:
        """That one text was kept in the backups folder, and that the warning names it, and the alert its folder."""
        (kept,) = self.kept()
        self.assertEqual(kept.read_bytes(), NEW.encode())
        self.assertEqual(self.saved(), [])
        self.alert.assert_called_once()
        title, message = self.alert.call_args.args[1:]
        self.assertEqual(title, names.ALERT + names.NOTE_KEPT)
        called = f"Acme, Engineer - UK/{note}.md"
        for said, how in (
            (message, (f"{ui.short(kept.parent)}/", f"{called} was cut short, and ")),
            ("\n".join(self.log.output), (ui.short(kept), f"{called} was being written")),
        ):
            for word in (*words, *how):
                self.assertIn(word, said)

    def test_a_note_somebody_typed_in_since_is_left_as_it_is(self) -> None:
        self.cut()
        files.write_text(self.note, "I typed this since.\n")
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), "I typed this since.\n")
        self.told("changed since")

    def test_lines_somebody_took_from_the_end_since_come_back_once_and_that_is_said(self) -> None:
        self.cut(NEW.encode())  # whole: stopped just before the saved text was removed
        files.write_text(self.note, NEW[:-14])
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW)
        self.assertIn("If you deleted lines from its end since then, they are back", "\n".join(self.log.output))
        files.write_text(self.note, NEW[:-14])
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW[:-14])

    def test_a_note_that_has_gone_is_not_made_again(self) -> None:
        self.cut()
        self.note.unlink()
        unfinished_notes.finish_writes()
        self.assertFalse(self.note.exists())
        self.told("not there now")

    def test_a_role_that_was_moved_is_not_made_again(self) -> None:
        self.cut()
        self.folder.rename(self.vault / "Archive")
        unfinished_notes.finish_writes()
        self.assertFalse(self.folder.exists())
        self.told("not there now")

    @posix_only("a link needs a right that Windows gives an administrator")
    def test_a_link_out_of_the_vault_is_never_written_through(self) -> None:
        outside = self.tmp / "outside.md"
        outside.write_bytes(b"")
        self.cut()
        self.note.unlink()
        self.note.symlink_to(outside)
        unfinished_notes.finish_writes()
        self.assertEqual(outside.read_bytes(), b"")
        self.told("not in your vault")

    @posix_only("a link needs a right that Windows gives an administrator")
    def test_a_folder_that_became_a_link_out_of_the_vault_is_never_written_through(self) -> None:
        self.cut()
        self.folder.rename(self.tmp / "elsewhere")
        self.folder.symlink_to(self.tmp / "elsewhere")
        unfinished_notes.finish_writes()
        self.assertEqual((self.tmp / "elsewhere" / "Application.md").read_bytes(), b"")
        self.told("not in your vault")

    def test_a_note_outside_the_vault_the_settings_name_now_is_left_alone(self) -> None:
        self.cut()
        (self.tmp / "vault two").mkdir()  # it starts with the old one's path, and is not inside it
        self.settings(self.tmp / "vault two")
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), "")
        self.told("not in your vault")

    def test_nothing_happens_while_the_vault_or_the_settings_cannot_be_read(self) -> None:
        self.cut()
        changes: tuple[Callable[[], object], ...] = (
            lambda: self.settings(self.tmp / "not connected"),
            lambda: files.write_text(self.tmp / "config.toml", "vault = [\n"),
            lambda: files.write_text(self.tmp / "config.toml", "locale = 1\n"),
            (self.tmp / "config.toml").unlink,
        )
        for change in changes:
            change()
            unfinished_notes.finish_writes()
            self.assertEqual((self.text(), len(self.saved()), self.kept()), ("", 1, []))
        self.settings(self.vault)
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW)

    def test_a_note_only_in_the_cloud_waits_until_it_is_downloaded(self) -> None:
        self.cut()
        cloud = {self.note}
        with only_in_cloud(cloud):
            unfinished_notes.finish_writes()
            self.assertEqual(len(self.saved()), 1)
            cloud.clear()
            unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved()), (NEW, []))

    def test_a_damaged_saved_text_is_removed_and_stops_nothing(self) -> None:
        self.cut()
        folder = self.saved()[0].parent
        whole = json.loads(self.saved()[0].read_text(encoding="utf-8"))
        for n, bad in enumerate(
            [b"", b"{", b"\xff\xfe", b"[]", b"null", b"7", b"[" * 100_000]
            + [json.dumps(whole | change).encode() for change in ({"note": 7}, {"note": "Roles/x.md"}, {"new": None}, {"old": 3}, {"note": "/a\0b"})]
        ):  # fmt: skip
            (folder / f"0{n}.json").write_bytes(bad)
        unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved(), self.kept()), (NEW, [], []))

    def test_one_that_cannot_be_dealt_with_is_left_and_the_rest_are_finished(self) -> None:
        self.cut()
        (self.saved()[0].parent / "00.json").mkdir()  # it sorts first, and reading it fails
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW)
        self.assertEqual([p.name for p in self.saved()], ["00.json"])

    def test_a_second_stop_during_the_repair_is_repaired_too(self) -> None:
        self.cut()
        with self.disk(NEW.encode()[:20], KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
            unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW[:20])
        unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved()), (NEW, []))

    def test_a_repair_a_full_disk_refuses_is_said_once_and_tried_again_later(self) -> None:
        self.cut()
        with self.disk(), mock.patch.object(files, "write_text", side_effect=FULL) as write:
            for _ in range(3):  # the watcher looks every two seconds: each try is a revision for a sync tool
                unfinished_notes.finish_writes()
            write.assert_called_once()
            self.assertEqual(sum("cannot be finished yet" in line for line in self.log.output), 1)
        with mock.patch.object(unfinished_notes, "RETRY_AFTER", 0.0):
            unfinished_notes.finish_writes()
        self.assertEqual((self.text(), self.saved()), (NEW, []))

    def test_a_full_disk_keeps_the_saved_text_when_it_cannot_go_to_the_backups(self) -> None:
        self.cut()
        files.write_text(self.note, "I typed this since.\n")
        with mock.patch.object(files, "to_disk", side_effect=FULL):
            unfinished_notes.finish_writes()
        self.assertEqual((len(self.saved()), self.kept()), (1, []))

    def test_a_write_another_program_is_in_the_middle_of_is_left_to_it(self) -> None:
        self.cut()
        with mock.patch.object(saved_files, "_take_os_lock", side_effect=OSError(errno.EAGAIN, "held")):
            unfinished_notes.finish_writes()
        self.assertEqual((self.text(), len(self.saved())), ("", 1))

    def test_two_kept_texts_never_share_a_file(self) -> None:
        for _ in range(3):
            files.write_text(self.note, OLD)
            self.cut()
            files.write_text(self.note, "Mine.\n")
            unfinished_notes.finish_writes()
        self.assertEqual(len(self.kept()), 3)

    def test_every_command_but_help_finishes_notes_first(self) -> None:
        from rolecrawl import cli

        with (
            mock.patch.object(unfinished_notes, "finish_writes") as finish,
            mock.patch("sys.argv", ["rolecrawl"]),
            mock.patch.dict(os.environ),
            mock.patch("rolecrawl.relocate.pending", return_value=False),
            mock.patch("rolecrawl.restructure.pending_now", return_value=False),
            mock.patch("rolecrawl.rename.pending_now", return_value=False),
            mock.patch("rolecrawl.calibrate.main"),
        ):
            cli.run("calibrate", "calibrate", "main", ["--help"])
            finish.assert_not_called()
            cli.run("calibrate", "calibrate", "main", [])
            finish.assert_called_once()


if __name__ == "__main__":
    unittest.main()
