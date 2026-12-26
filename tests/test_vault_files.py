"""Tests for vault_files.py: a note is written whole or not at all, one or several at once."""

from __future__ import annotations

import contextlib
import errno
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    draft,
    files,
    layout,
    notify,
    publish,
    saved_files,
    status,
    unfinished_notes,
    vault_files,
    web,
)

from .support import (
    CFG,
    NOTHING_SET_UP,
    own_state_folder,
    posix_only,
)


class NotesInAnotherEncoding(unittest.TestCase):
    """A note another program saved as something other than UTF-8 stops what reads it, by name, and is not changed."""

    BYTES = b'---\ncompany: "Acme"\nstatus: "To draft"\n---\ncaf\xe9\n'

    def setUp(self) -> None:
        own_state_folder(self)
        tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-encoding-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        self.cfg = CFG | {"vault": tmp, "tracker_dir": tmp, "roles_dir": tmp / "Roles"}
        self.folder = tmp / "Roles" / "Acme"
        self.folder.mkdir(parents=True)
        for name in ("Index", "Application"):
            (self.folder / f"{name}.md").write_bytes(self.BYTES)

    def test_each_reader_names_the_note_and_leaves_it_as_it_is(self) -> None:
        index, application = self.folder / "Index.md", self.folder / "Application.md"
        readers: dict[str, tuple[Path, Callable[[], object]]] = {
            "a command that lists the roles": (index, lambda: list(publish.tracked_roles(self.cfg))),
            "a new status": (index, lambda: draft.set_status(index, "Drafting", only_from="To draft")),
            "a property": (index, lambda: vault_files.change_field(index, "research", True)),
            "a line in the Log": (application, lambda: draft.log(self.cfg, self.folder, "a line")),
            "the list of documents": (application, lambda: layout.refresh_documents(self.cfg)),
        }
        for what, (note, read) in readers.items():
            with self.subTest(what):
                with self.assertRaises(files.NotTextError) as stop:
                    read()
                self.assertIn(f"{note} is not UTF-8 text", str(stop.exception.code))
                self.assertIn("Acme/", stop.exception.summary)
                self.assertNotIn(str(self.folder.parent), stop.exception.summary)  # an alert leaves your folders out
                self.assertEqual(note.read_bytes(), self.BYTES)

    def test_the_export_still_leaves_it_out_and_names_it(self) -> None:
        skipped: list[Path] = []
        self.assertEqual(list(publish.tracked_roles(self.cfg, on_error=lambda p, _: skipped.append(p))), [])
        self.assertEqual(skipped, [self.folder / "Index.md"])


OLD = '---\nstatus: "Applied"\n---\n\n## Log\n\n- I rang them. Zoë, 日本\n'


NEW = OLD.replace("Applied", "Interviewing") + "- And again.\n"


FULL = OSError(errno.ENOSPC, "No space left on device")


class VaultWrites(unittest.TestCase):
    """A vault, a settings file that names it, and folders of the test's own for the state and the backups."""

    def setUp(self) -> None:
        self.state = own_state_folder(self)
        self.tmp = Path(tempfile.mkdtemp(prefix="rolecrawl-notes-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.vault, self.backups = self.tmp / "vault", self.tmp / "backups"
        self.folder = self.vault / "Roles" / "Acme, Engineer - UK"
        self.folder.mkdir(parents=True)
        self.note = self.folder / "Application.md"
        files.write_text(self.note, OLD)
        self.settings(self.vault)
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(self.tmp / "config.toml")}))
        self.enterContext(mock.patch.object(saved_files, "BACKUPS", self.backups))
        self.enterContext(mock.patch.object(unfinished_notes, "_refused", {}))
        self.enterContext(mock.patch.object(saved_files, "NOTE_LOCK_WAIT", 0.0))
        self.alert = self.enterContext(mock.patch.object(notify, "send"))
        self.log = self.enterContext(self.assertLogs("rolecrawl.common", "DEBUG"))
        web._log.debug("so that assertLogs never fails for want of a line")

    def settings(self, vault: Path) -> None:
        files.write_text(self.tmp / "config.toml", f"vault = {files.toml_value(str(vault))}\n")

    def saved(self) -> list[Path]:
        return list((self.state / vault_files.WRITING).iterdir()) if (self.state / vault_files.WRITING).exists() else []

    def kept(self) -> list[Path]:
        return [p for p in self.backups.rglob("*") if p.is_file()]

    def text(self, note: Path | None = None) -> str:
        return (note or self.note).read_text(encoding="utf-8")

    @contextlib.contextmanager
    def flushed(self, held: Callable[[], object]) -> Iterator[list[tuple[int, object]]]:
        """Each time the system is asked to write a file to the disk: how many texts are saved, and what `held` says."""
        steps: list[tuple[int, object]] = []
        with mock.patch.object(os, "fsync", side_effect=lambda _: steps.append((len(self.saved()), held()))):
            yield steps

    @contextlib.contextmanager
    def disk(self, leaves: bytes = b"", error: BaseException = FULL, back: bool = True) -> Any:
        """A write of a note that empties it, leaves `leaves` and stops with `error`. With `back` false, the old text
        is refused too, so the note stays as the write left it, as it does when the program is killed."""

        def write(path: Path, *_: object, **__: object) -> None:
            path.write_bytes(leaves)
            raise error

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(files, "write_text", side_effect=write))
            if not back:
                stack.enter_context(mock.patch.object(files, "put_back", return_value=False))
                stack.enter_context(mock.patch.object(Path, "unlink", side_effect=FULL))
            yield

    def cut(self, leaves: bytes = b"", note: Path | None = None, new: str = NEW) -> None:
        """Leave a note as a program killed in the middle of writing it does."""
        with self.disk(leaves, back=False), self.assertRaises(OSError):
            vault_files.write_note(note or self.note, new)
        self.assertEqual(len(self.saved()), 1)


class NotesAreWrittenWhole(VaultWrites):
    """write_note: a write that fails leaves the note as it was."""

    def test_a_note_is_written_and_its_saved_text_is_gone_afterwards(self) -> None:
        vault_files.write_note(self.note, NEW)
        self.assertEqual(self.note.read_bytes(), NEW.encode())
        self.assertEqual(self.saved(), [])

    def test_the_saved_text_is_on_the_disk_before_the_note_is_emptied_and_the_note_before_that_goes(self) -> None:
        with self.flushed(self.text) as steps:
            vault_files.write_note(self.note, NEW)
        self.assertEqual(steps, [(1, OLD), (1, NEW)])

    def test_a_note_that_is_finished_later_is_on_the_disk_before_its_saved_text_goes(self) -> None:
        self.cut(NEW.encode()[:10])
        with self.flushed(self.text) as steps:
            unfinished_notes.finish_writes()
        self.assertEqual((steps, self.saved()), ([(1, NEW)], []))

    def test_a_note_is_changed_and_written_under_the_lock_so_no_other_change_to_it_is_lost(self) -> None:
        held: list[tuple[str, bool]] = []
        write = files.write_text

        def writes(path: Path, text: str, *, flush: bool = False) -> None:
            held.append(("written", saved_files.holding_lock()))
            write(path, text, flush=flush)

        def changes(text: str) -> str:
            held.append(("changed", saved_files.holding_lock()))
            return text + "More.\n"

        with mock.patch.object(files, "write_text", side_effect=writes):
            vault_files.write_note(self.note, NEW)
            vault_files.change_note(self.note, changes)
        self.assertEqual(self.text(), NEW + "More.\n")
        self.assertEqual(held, [("written", True), ("changed", True), ("written", True)])

    @posix_only("Windows keeps no such mode")
    def test_the_saved_text_is_readable_by_you_alone(self) -> None:
        self.cut()
        self.assertEqual(self.saved()[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.saved()[0].parent.stat().st_mode & 0o777, 0o700)

    def test_every_writer_of_a_note_leaves_it_as_it_was_on_a_full_disk(self) -> None:
        from rolecrawl import draft, migrate, research, restructure, tracker

        cfg = CFG | {"vault": str(self.vault), "tracker_dir": self.vault, "roles_dir": self.vault / "Roles"}
        cfg |= {"roles_folder": "Roles", "apps_dir": None}
        files.write_text(self.vault / "Daily.md", "Mine. [[Roles/Acme, Engineer - UK/Research]] [[Acme]]\n")
        files.write_text(self.folder / "CV.pdf", "x")  # a document the Application note does not list yet
        index = self.folder / "Index.md"
        files.write_text(index, '---\nstatus: "To draft"\nlisting: "Open"\n---\n\n## My notes\n\nMine.\n')
        obsidian = self.vault / ".obsidian"
        obsidian.mkdir()
        files.write_text(obsidian / "types.json", '{"types": {"mine": "date"}}')
        files.write_text(self.vault / "Status.md", "- **Last run:** 2026-12-01 10:00, 1 role added\n")
        before = {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}
        writers: dict[str, Callable[[], object]] = {
            "research": lambda: research.write_if_changed(self.note, NEW),
            "roles": lambda: layout.refresh_documents(cfg),
            "liveness": lambda: vault_files.change_field(index, "listing", "Closed"),
            "draft": lambda: draft.set_status(index, "Drafting", only_from="To draft"),
            "publish": lambda: status.save_status(cfg, {"Last run": "today"}, NOTHING_SET_UP),
            "tracker": lambda: tracker.write(cfg),
            "init, links to older notes": lambda: restructure.relink(cfg),
            "init, links to moved notes": lambda: migrate.relink(self.vault, cfg, {"Acme": "Acme - UK"}, apply=True),
        }
        for name, write in writers.items():
            with self.subTest(name), self.disk(b"---\n"), self.assertRaises(OSError):
                write()
            self.assertEqual({p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}, before, name)
            self.assertEqual(self.saved(), [], name)

    def test_a_new_note_that_is_refused_leaves_no_file(self) -> None:
        with self.disk(b"---\n"), self.assertRaises(OSError):
            vault_files.write_note(self.folder / "Company.md", NEW)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["Application.md"])
        self.assertEqual(self.saved(), [])

    def test_a_text_that_cannot_be_saved_first_leaves_the_note_untouched(self) -> None:
        os.utime(self.note, (1_000_000, 1_000_000))
        with mock.patch.object(files, "to_disk", side_effect=FULL), self.assertRaises(OSError):
            vault_files.write_note(self.note, NEW)
        self.assertEqual((self.text(), self.note.stat().st_mtime), (OLD, 1_000_000))
        self.assertEqual(self.saved(), [])

    def test_text_that_utf8_cannot_hold_leaves_the_note_untouched(self) -> None:
        with self.assertRaises(UnicodeEncodeError):
            vault_files.write_note(self.note, NEW + "\ud83d")
        self.assertEqual(self.text(), OLD)

    def test_ctrl_c_in_the_middle_of_a_write_puts_the_note_back(self) -> None:
        with self.disk(b"---", KeyboardInterrupt()), self.assertRaises(KeyboardInterrupt):
            vault_files.write_note(self.note, NEW)
        self.assertEqual(self.text(), OLD)
        self.assertEqual(self.saved(), [])

    def test_a_note_whose_folder_moved_at_that_moment_is_not_made_again(self) -> None:
        self.folder.rename(self.vault / "Moved")
        with self.assertRaises(FileNotFoundError):
            vault_files.write_note(self.note, NEW)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.saved(), [])

    def test_a_file_system_that_cannot_flush_still_takes_a_note(self) -> None:
        with mock.patch.object(os, "fsync", side_effect=OSError(errno.EINVAL, "Invalid argument")):
            vault_files.write_note(self.note, NEW)
        self.assertEqual(self.text(), NEW)

    def test_a_note_still_cut_short_is_not_written_from_what_is_left_of_it(self) -> None:
        self.cut(NEW.encode()[:10])
        with self.assertRaises(OSError):
            vault_files.write_note(self.note, self.text() + "a line")
        unfinished_notes.finish_writes()
        self.assertEqual(self.text(), NEW)

    def test_the_text_a_damaged_name_or_encoding_holds_is_saved_as_it_is(self) -> None:
        self.note.write_bytes(b"caf\xe9\n")
        with self.disk(b""), self.assertRaises(OSError):
            vault_files.write_note(self.note, NEW)
        self.assertEqual(self.note.read_bytes(), b"caf\xe9\n")


class SeveralNotesAtOnce(VaultWrites):
    """write_together: all of a role's notes have their new text, or none does."""

    NAMES = ("Preparation", "Application", "Index")  # the first is made by it

    def setUp(self) -> None:
        super().setUp()
        files.write_text(self.folder / "Index.md", OLD)
        self.before = self.held()

    def held(self) -> dict[str, bytes]:
        return {p.stem: p.read_bytes() for p in self.folder.iterdir()}

    def write(self) -> None:
        notes = [self.folder / f"{name}.md" for name in self.NAMES]
        with saved_files.locked():
            vault_files.write_together([(p, f"{p.stem}\n{NEW}", p.read_bytes() if p.exists() else None) for p in notes])

    def new(self) -> dict[str, bytes]:
        return {name: f"{name}\n{NEW}".encode() for name in self.NAMES}

    def failing_at(self, n: int, error: BaseException) -> Any:
        """The disk takes `n` notes, and leaves the next one cut short."""
        real = files.write_text
        taken: list[Path] = []

        def write(path: Path, text: str, flush: bool = False) -> None:
            if len(taken) == n:
                path.write_bytes(text.encode()[:9])
                raise error
            taken.append(path)
            real(path, text, flush)

        return mock.patch.object(files, "write_text", side_effect=write)

    def test_all_are_written_and_their_saved_text_is_gone_afterwards(self) -> None:
        self.write()
        self.assertEqual((self.held(), self.saved()), (self.new(), []))

    def written(self) -> list[str]:
        return [name for name in self.NAMES if self.held().get(name) == self.new()[name]]

    def test_each_note_is_on_the_disk_before_their_saved_text_goes(self) -> None:
        with self.flushed(self.written) as steps:
            self.write()
        self.assertEqual(steps, [(1, list(self.NAMES[:n])) for n in range(4)])

    def test_those_finished_later_are_on_the_disk_before_their_saved_text_goes(self) -> None:
        stopped = mock.patch.object(vault_files, "_undone", return_value=False)
        with self.failing_at(1, FULL), stopped, self.assertRaises(OSError):
            self.write()
        with self.flushed(self.written) as steps:
            unfinished_notes.finish_writes()
        self.assertEqual(steps, [(1, list(self.NAMES[:n])) for n in (2, 3)])

    def test_a_write_that_fails_at_any_of_them_puts_all_of_them_back(self) -> None:
        for n in range(3):
            for error in (FULL, KeyboardInterrupt()):
                with self.subTest(n, error=error), self.failing_at(n, error), self.assertRaises(type(error)):
                    self.write()
                self.assertEqual((self.held(), self.saved()), (self.before, []))

    def test_a_program_really_killed_at_any_of_them_has_them_all_written_at_the_next_start(self) -> None:
        kill = (
            "import os, sys; from pathlib import Path; from rolecrawl import files, saved_files, vault_files\n"
            "folder, n, real = Path(sys.argv[1]), int(sys.argv[2]), files.write_text\n"
            "def write(path, text, flush=False):\n"
            "    global n\n"
            "    if n == 0: path.write_bytes(text.encode()[: int(sys.argv[3])]); os._exit(9)\n"
            "    n -= 1; real(path, text, flush)\n"
            "files.write_text = write\n"
            "notes = [folder / f'{name}.md' for name in sys.argv[4:]]\n"
            "new = sys.stdin.buffer.read().decode()\n"
            "with saved_files.locked():\n"
            "    vault_files.write_together([(p, f'{p.stem}\\n{new}', p.read_bytes() if p.exists() else None) for p in notes])\n"
        )
        env = os.environ | {"PYTHONPATH": str(saved_files.ROOT / "src"), "XDG_STATE_HOME": str(self.tmp / "xdg")}
        for n in range(3):
            for left in (0, 9):
                with self.subTest(n, left=left):
                    (self.folder / "Preparation.md").unlink(missing_ok=True)
                    for name, text in self.before.items():
                        (self.folder / f"{name}.md").write_bytes(text)
                    given = [str(self.folder), str(n), str(left), *self.NAMES]
                    done = subprocess.run(
                        [sys.executable, "-c", kill, *given], input=NEW.encode(), env=env, check=False
                    )
                    self.assertEqual(done.returncode, 9)
                    self.assertNotEqual(self.held(), self.new())
                    with mock.patch.object(saved_files, "STATE", self.tmp / "xdg" / "rolecrawl"):
                        unfinished_notes.finish_writes()
                        self.assertEqual((self.held(), self.saved()), (self.new(), []))
        self.alert.assert_not_called()

    def test_one_that_you_saved_meanwhile_leaves_every_one_as_it_is(self) -> None:
        index = self.folder / "Index.md"
        with saved_files.locked(), self.assertRaises(vault_files.NoteChangedError):
            vault_files.write_together([(self.note, NEW, OLD.encode()), (index, NEW, b"what it held before you typed")])
        self.assertEqual((self.held(), self.saved()), (self.before, []))

    def saving_at(self, n: int, name: str, mine: bytes | None) -> Any:
        """You save the note called `name`, or with None delete it, once `n` notes are written."""
        real = files.write_text
        taken: list[Path] = []

        def write(path: Path, text: str, flush: bool = False) -> None:
            real(path, text, flush)
            taken.append(path)
            if len(taken) == n:
                note = self.folder / f"{name}.md"
                note.unlink() if mine is None else note.write_bytes(mine)

        return mock.patch.object(files, "write_text", side_effect=write)

    def test_one_that_you_save_before_its_turn_keeps_your_text_and_the_others_go_back(self) -> None:
        for n, name in ((1, "Application"), (1, "Index"), (2, "Index")):
            with (
                self.subTest(n, name=name),
                self.saving_at(n, name, b"Mine now.\n"),
                self.assertRaises(vault_files.NoteChangedError) as e,
            ):
                self.write()
            self.assertEqual(e.exception.filename, str(self.folder / f"{name}.md"))
            self.assertEqual((self.held(), self.saved()), (self.before | {name: b"Mine now.\n"}, []))
            (self.folder / f"{name}.md").write_bytes(self.before[name])

    def test_one_that_you_save_after_its_turn_is_not_put_back_over_your_text(self) -> None:
        for mine in (b"Mine now.\n", f"Application\n{NEW}And mine.\n".encode()):
            real = files.write_text

            def write(path: Path, text: str, flush: bool = False, mine: bytes = mine, real: Any = real) -> None:
                if path.stem == "Index":  # its write fails, and by now you have saved the one before it
                    (self.folder / "Application.md").write_bytes(mine)
                    raise FULL
                real(path, text, flush)

            with (
                self.subTest(mine),
                mock.patch.object(files, "write_text", side_effect=write),
                self.assertRaises(OSError),
            ):
                self.write()
            self.assertIn("it keeps what was saved", self.log.output[-1])
            self.assertEqual((self.held(), self.saved()), (self.before | {"Application": mine}, []))
            (self.folder / "Application.md").write_bytes(self.before["Application"])

    def test_one_that_you_changed_after_a_stop_stays_and_its_new_text_is_in_the_backups(self) -> None:
        with (
            self.failing_at(1, FULL),
            mock.patch.object(vault_files, "_undone", return_value=False),
            self.assertRaises(OSError),
        ):
            self.write()
        files.write_text(self.folder / "Index.md", "Mine now.\n")
        unfinished_notes.finish_writes()
        self.assertEqual(self.held(), self.new() | {"Index": b"Mine now.\n"})
        [kept] = self.kept()
        self.assertEqual(kept.read_bytes(), self.new()["Index"])
        self.assertEqual(self.saved(), [])
        self.alert.assert_called_once()

    def test_a_damaged_file_of_saved_texts_is_dropped(self) -> None:
        copy = saved_files.STATE / vault_files.WRITING / f"x{vault_files.TOGETHER}"
        files.make_dir(copy.parent)
        for text in ("", "{}", '{"together": [{"note": 1}]}', '{"together": 3}'):
            files.write_text(copy, text)
            unfinished_notes.finish_writes()
            self.assertEqual((self.held(), self.saved()), (self.before, []), text)
