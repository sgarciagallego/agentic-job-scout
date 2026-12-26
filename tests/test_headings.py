"""Tests for headings.py: rolecrawl's own title headings taken out of existing notes, and nothing else."""

from __future__ import annotations

import contextlib
import errno
import io
import os
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    draft,
    files,
    headings,
    init,
    layout,
    names,
    research,
    restructure,
    roles,
    saved_files,
    ui,
    vault_files,
)

from .support import CFG, own_state_folder, vault_hashes, wait_for

FOLDER = "🧭 Projects (new)/Role Hunt"
MINE = "\n## My notes\n\n# A heading of mine\n\n- Ask about the 4-day week 🚀  \n\n\n- Second\n"
LOG = "\n## Log\n\n- 2026-12-20: researched in depth.\n"


class OldNotes(unittest.TestCase):
    """A vault whose notes were written before 5.1.0, in a tracker folder with emoji and parentheses."""

    def setUp(self) -> None:
        own_state_folder(self)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tracker = self.root / FOLDER
        self.cfg = CFG | {
            "vault": str(self.root),
            "tracker_dir": self.tracker,
            "roles_dir": self.tracker / "Roles",
            "runs_dir": self.tracker / "Runs",
            "roles_folder": f"{FOLDER}/Roles",
        }
        self.backups = self.root / "backups"
        self.enterContext(mock.patch.object(headings, "BACKUPS", self.backups))
        self.acme = self.role("Roles/Acme, Engineer - UK", '"Acme"', '"Engineer"', "# Acme: Engineer", "# Acme")
        self.quote = self.role(
            "Archive/Quote Q Co Labs, Dev Web (React) - UK",
            '"Quote \\"Q\\" Co: Labs"',
            '"Dev: Web (React)"',
            '# Quote "Q" Co: Labs: Dev: Web (React)',
            '# Quote "Q" Co: Labs',
            status="Not applying",
        )
        (self.tracker / "Runs").mkdir()
        self.run_note = self.write(
            self.tracker / "Runs/2026-12-20.md", "---\ndate: 2026-12-20\n---\n\n# Job search run, 2026-12-20\n\n- x\n"
        )

    def write(self, path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        self.settle(path)
        return path

    def settle(self, path: Path) -> None:
        os.utime(path, (1_700_000_000, 1_700_000_000))

    def role(self, where: str, company: str, title: str, index: str, top: str, status: str = "Shortlisted") -> Path:
        folder = self.tracker / where
        head = f'---\ncompany: {company}\nrole: {title}\nstatus: "{status}"\n---\n\n'
        self.write(folder / "Index.md", f"{head}{index}\n\nlinks\n\n## Summary\n\nx\n{MINE}")
        self.write(folder / "Ad.md", f"---\nsource: x\n---\n\n{index}\n\n# About us\n\nWidgets.\n")
        self.write(folder / "Company.md", f"---\ndepth: x\n---\n\n{top}\n\nResearched.\n\n## Mission\n\nx\n")
        self.write(folder / "Application.md", f"---\nrating: 4\n---\n\n# {folder.name}: application\n{LOG}")
        return folder

    def hashes(self) -> dict[str, str]:
        return vault_hashes(self.tracker)

    def offer(self, answer: bool = True, d: bool = False) -> tuple[mock.Mock, str]:
        err = io.StringIO()
        with mock.patch.object(init, "yes", return_value=answer) as yes, contextlib.redirect_stderr(err):
            init.offer_note_changes(self.cfg, d)
        return yes, " ".join(err.getvalue().split())


class TakingThemOut(OldNotes):
    def test_only_the_title_and_one_blank_line_go_from_every_note_archived_ones_included(self) -> None:
        before = {p: p.read_bytes() for p in self.tracker.rglob("*.md")}
        self.assertEqual(len(before), 9)
        ours, others, cloud = headings.find(self.cfg)
        self.assertEqual((sorted(ours), others, cloud), (sorted(before), [], []))
        done = headings.apply(self.cfg, ours)
        self.assertEqual((len(done.changed), done.left), (9, []))
        for path, raw in before.items():
            with self.subTest(path.name):
                title = headings.title_of(self.cfg, path).encode() + b"\n\n"
                self.assertEqual(raw.count(title), 1)
                self.assertEqual(path.read_bytes(), raw.replace(title, b""))
                self.assertEqual((done.backup / path.relative_to(self.tracker)).read_bytes(), raw)

    def test_what_is_left_is_what_a_new_note_has_so_a_run_writes_no_application_note(self) -> None:
        path = self.acme / "Application.md"
        self.write(path, roles.application_note(self.cfg, self.acme.name, existing=path.read_text(encoding="utf-8")))
        self.assertTrue(path.read_text(encoding="utf-8").startswith("---\nrating: 4\n---\n\n# Acme"))
        before = self.hashes()
        self.assertEqual(layout.refresh_documents(self.cfg), 0)  # the first run after the update
        self.assertEqual(self.hashes(), before)
        headings.apply(self.cfg, headings.find(self.cfg)[0])
        self.assertEqual(layout.refresh_documents(self.cfg), 0)  # and the first after the clean-up

    def test_a_heading_you_changed_or_a_role_you_renamed_keeps_its_title(self) -> None:
        self.write(
            self.acme / "Index.md",
            (self.acme / "Index.md").read_text(encoding="utf-8").replace("# Acme: Engineer", "# Acme: my favourite"),
        )
        self.write(self.acme / "Company.md", "---\ndepth: x\n---\n\nA line of mine.\n\n# Acme\n")
        self.write(self.acme / "Ad.md", "---\nsource: x\n---\n\n# Acme: Engineer \n\nTrailing space.\n")
        renamed = self.quote.rename(self.quote.with_name("Quote Co"))
        before = self.hashes()
        ours, others, _ = headings.find(self.cfg)
        kept = {self.acme / "Index.md", self.acme / "Ad.md", renamed / "Application.md"}
        self.assertEqual(set(others), kept)
        self.assertFalse({*kept, self.acme / "Company.md"} & set(ours))
        headings.apply(self.cfg, ours)
        for path in [*kept, self.acme / "Company.md"]:
            key = path.relative_to(self.tracker).as_posix()
            self.assertEqual(self.hashes()[key], before[key])

    def test_windows_line_endings_stay(self) -> None:
        path = self.acme / "Company.md"
        raw = path.read_bytes().replace(b"\n", b"\r\n")
        path.write_bytes(raw)
        self.settle(path)
        headings.apply(self.cfg, [path])
        self.assertEqual(path.read_bytes(), raw.replace(b"# Acme\r\n\r\n", b""))

    def test_the_properties_can_be_as_obsidian_writes_them(self) -> None:
        path = self.quote / "Index.md"
        text = path.read_text(encoding="utf-8").replace('"Quote \\"Q\\" Co: Labs"', "'Quote \"Q\" Co: Labs'")
        self.write(path, text)
        self.assertIn(path, headings.find(self.cfg)[0])

    def test_a_card_you_add_and_a_note_of_yours_in_runs_are_never_touched(self) -> None:
        card = self.write(self.tracker / "Roles/Beta.md", '---\nstatus: "To add"\n---\n\n# Beta\n')
        own = self.write(self.tracker / "Runs/Ideas.md", "# Job search run, Ideas\n\nMine.\n")
        self.assertFalse({card, own} & set(headings.notes(self.cfg)))


class WhileOthersWrite(OldNotes):
    """Nothing you, a sync tool or the watcher writes meanwhile is lost."""

    def test_a_note_you_change_between_the_look_and_the_write_keeps_your_change(self) -> None:
        ours = headings.find(self.cfg)[0]
        path = self.acme / "Index.md"
        self.write(path, path.read_text(encoding="utf-8") + "- Added since\n")
        done = headings.apply(self.cfg, ours)
        self.assertIn(path, done.changed)
        self.assertTrue(path.read_text(encoding="utf-8").endswith("- Added since\n"))

    def test_a_note_written_while_it_is_copied_is_left_for_the_next_init(self) -> None:
        path, real = self.acme / "Index.md", Path.write_bytes

        def copy_then_edit(target: Path, data: bytes) -> int:
            n = real(target, data)
            if self.backups in target.parents:
                real(path, data + b"- Typed now\n")
            return n

        with mock.patch.object(Path, "write_bytes", copy_then_edit):
            done = headings.apply(self.cfg, [path])
        self.assertEqual((done.changed, done.left), ([], [path]))
        self.assertTrue(path.read_bytes().endswith(b"- Typed now\n"))

    def test_a_note_changed_a_moment_ago_or_being_drafted_is_left(self) -> None:
        os.utime(self.acme / "Ad.md")
        index = self.quote / "Index.md"
        self.write(index, index.read_text(encoding="utf-8").replace("Not applying", names.DRAFTING))
        before = self.hashes()
        done = headings.apply(self.cfg, [self.acme / "Ad.md", index, self.quote / "Application.md"])
        self.assertEqual(done.changed, [])
        self.assertEqual(self.hashes(), before)

    def test_a_role_archived_meanwhile_is_left_and_no_folder_comes_back(self) -> None:
        ours = headings.find(self.cfg)[0]
        roles.archive(self.cfg, self.acme)
        done = headings.apply(self.cfg, ours)
        self.assertEqual(len(done.left), 4)
        self.assertFalse(self.acme.exists())

    def at_the_last_moment(self, path: Path, write: Callable[[], object]) -> None:
        """Clean `path` while another thread starts `write` just before the clean-up's own write."""
        real, started = files.write_text, []

        def late(target: Path, text: str, **how: bool) -> None:
            if target == path:
                other = threading.Thread(target=write)
                other.start()
                other.join(0.3)  # time to write, if nothing holds it back
                started.append(other)
            real(target, text, **how)

        with mock.patch.object(files, "write_text", late):
            done = headings.apply(self.cfg, [path])
        started[0].join()
        self.assertEqual(done.changed, [path])

    def test_a_status_the_watcher_sets_at_that_moment_is_kept(self) -> None:
        path = self.acme / "Index.md"
        self.at_the_last_moment(path, lambda: draft.set_status(path, names.TO_DRAFT, only_from=names.SHORTLISTED))
        text = path.read_text(encoding="utf-8")
        self.assertIn(f'status: "{names.TO_DRAFT}"', text)
        self.assertNotIn("# Acme: Engineer", text)

    def test_a_log_line_the_watcher_adds_at_that_moment_is_kept(self) -> None:
        path = self.acme / "Application.md"
        self.at_the_last_moment(path, lambda: draft.log(self.cfg, self.acme, "drafting started."))
        text = path.read_text(encoding="utf-8")
        self.assertIn("drafting started.", text)
        self.assertIn("researched in depth.", text)
        self.assertNotIn(": application", text)

    def test_run_notes_of_both_names_are_found_in_order_of_time(self) -> None:
        for name in ("2026-12-20-1945", "2026-12-20-183042", "2026-12-20-1830", "2026-12-21-0700", "2026-12-20 plan"):
            self.write(self.tracker / f"Runs/{name}.md", "- x\n")
        found = [p.stem for p in headings.notes(self.cfg) if p.parent == self.cfg["runs_dir"]]
        timed = ["2026-12-20-1830", "2026-12-20-183042", "2026-12-20-1945", "2026-12-21-0700"]
        self.assertEqual(found, ["2026-12-20", *timed])

    def test_a_property_and_a_company_note_written_at_that_moment_are_kept(self) -> None:
        index = self.acme / "Index.md"
        self.at_the_last_moment(index, lambda: vault_files.change_field(index, "listing", "Closed"))
        self.assertIn("Closed", index.read_text(encoding="utf-8"))
        company = self.acme / "Company.md"
        with (
            mock.patch.object(research, "config", return_value=self.cfg),
            mock.patch.object(research, "read_evidence", return_value="x"),
            mock.patch.object(research, "find_out", return_value={"Mission": "Deep."}),
            mock.patch.object(research, "write_up", return_value={}),
        ):
            self.at_the_last_moment(company, lambda: research.deep("Acme"))
        self.assertIn("Deep.", company.read_text(encoding="utf-8"))

    def test_a_lock_held_for_long_leaves_the_titles_but_never_stops_a_status_or_a_log_line(self) -> None:
        index, stop, held = self.acme / "Index.md", threading.Event(), threading.Event()

        def hung() -> None:
            with saved_files.locked():
                held.set()
                wait_for(stop)

        other = threading.Thread(target=hung)
        other.start()
        wait_for(held)
        try:
            with (
                mock.patch.object(saved_files, "LOCK_WAIT", 0.05),
                mock.patch.object(saved_files, "NOTE_LOCK_WAIT", 0.05),
            ):
                todo = [index, self.acme / "Ad.md"]
                with mock.patch.object(headings, "rewrite") as rewrite:
                    self.assertEqual(headings.apply(self.cfg, todo).left, todo)
                rewrite.assert_not_called()
                self.assertTrue(draft.set_status(index, names.TO_DRAFT, only_from=names.SHORTLISTED))
                draft.log(self.cfg, self.acme, "drafting started.")
        finally:
            stop.set()
            other.join()
        self.assertIn(names.TO_DRAFT, index.read_text(encoding="utf-8"))
        self.assertIn("drafting started.", (self.acme / "Application.md").read_text(encoding="utf-8"))


class TheOffer(OldNotes):
    def test_yes_changes_them_and_a_second_init_asks_nothing(self) -> None:
        yes, said = self.offer()
        yes.assert_called_once()
        self.assertIn("9 notes start with a title rolecrawl wrote", said)
        self.assertIn("removes that line and the blank line after it, and changes nothing else", " ".join(said.split()))
        self.assertIn("new revision for a sync tool", said)
        self.assertIn("Changed 9 notes", said)
        after = self.hashes()
        yes, said = self.offer()
        yes.assert_not_called()
        self.assertEqual((said, self.hashes()), ("", after))

    def test_no_changes_nothing_and_makes_no_backup(self) -> None:
        before = self.hashes()
        _, said = self.offer(answer=False)
        self.assertIn("Nothing changed", said)
        self.assertEqual(self.hashes(), before)
        self.assertFalse(self.backups.exists())
        self.offer(answer=False)[0].assert_called_once()  # asked again next time

    def test_defaults_and_force_never_do_it(self) -> None:
        with mock.patch.object(headings, "find") as find:
            self.offer(d=True)
        find.assert_not_called()

    def test_notes_left_with_another_heading_are_counted(self) -> None:
        self.write(self.acme / "Company.md", "# Acme, my view\n")
        self.assertIn("1 note starts with another heading", self.offer(answer=False)[1])

    def test_it_asks_first_and_stops_on_yes_while_a_note_is_only_in_the_cloud_with_nothing_changed(self) -> None:
        before = self.hashes()
        with (
            mock.patch.object(files, "in_cloud", side_effect=lambda p: p == self.quote / "Company.md"),
        ):
            self.assertIn("Nothing changed", self.offer(answer=False)[1])  # no: the rest of init carries on
            with self.assertRaises(SystemExit) as stop:
                self.offer()
        self.assertIn("1 of your notes", str(stop.exception.code))
        self.assertEqual(self.hashes(), before)
        self.assertFalse(self.backups.exists())

    def test_notes_in_an_older_layout_wait_for_their_own_step(self) -> None:
        with mock.patch.object(restructure, "pending", return_value=[self.acme]):
            self.offer()[0].assert_not_called()


class AFailingDisk(OldNotes):
    """A write that fails stops the clean-up there, and says which note it was and where its whole text is."""

    def stopped(self, fails: Callable[[Path, int], bool]) -> tuple[str, dict[str, str], dict[str, str]]:
        """What init says when the writes `fails` picks (by path, and count of writes to it) empty the file and fail."""
        real, writes = Path.write_bytes, dict[Path, int]()

        def write(target: Path, data: bytes) -> int:
            writes[target] = writes.get(target, 0) + 1
            if fails(target, writes[target]):
                real(target, b"")
                raise OSError(errno.ENOSPC, "No space left on device")
            return real(target, data)

        before = self.hashes()
        with (
            mock.patch.object(Path, "write_bytes", write),  # the copies, and a text put back
            mock.patch.object(files, "write_text", lambda p, text, **_: write(p, text.encode())),  # the notes
            self.assertRaises(SystemExit) as stop,
        ):
            self.offer()
        return str(stop.exception.code), before, self.hashes()

    def second(self) -> Path:
        return headings.find(self.cfg)[0][1]

    def changed(self, before: dict[str, str], after: dict[str, str]) -> int:
        self.assertEqual(before.keys(), after.keys())
        return sum(before[k] != after[k] for k in before)

    def test_a_copy_that_fails_leaves_its_note_and_every_later_one(self) -> None:
        note = self.second()
        text = note.read_bytes()
        said, before, after = self.stopped(lambda p, _: p.name == note.name and self.backups in p.parents)
        self.assertIn(
            "could not be copied to the backups folder (No space left on device), so it was not changed", said
        )
        self.assertIn("1 note before it was changed, and no other", said)
        self.assertEqual((self.changed(before, after), note.read_bytes()), (1, text))

    def test_a_write_that_fails_has_the_text_put_back_and_stops(self) -> None:
        note = self.second()
        text = note.read_bytes()
        said, before, after = self.stopped(lambda p, n: p == note and n == 1)
        self.assertIn("could not be written (No space left on device). It is as it was", said)
        self.assertEqual((self.changed(before, after), note.read_bytes()), (1, text))

    def test_a_disk_that_goes_away_during_the_write_is_never_called_a_moved_note(self) -> None:
        note, real = self.second(), files.write_text
        text, folder, away = note.read_bytes(), note.parent, self.root / "away"

        def write(target: Path, data: str, **how: bool) -> None:
            if target == note:
                folder.rename(away)  # as when the vault's disk is unplugged: nothing is there any more
                raise OSError(errno.EIO, "Input/output error")
            real(target, data, **how)

        with mock.patch.object(files, "write_text", write), self.assertRaises(SystemExit) as stop:
            self.offer()
        said = str(stop.exception.code)
        self.assertIn("could not be written (Input/output error), and its text could not be put back", said)
        self.assertEqual(next(self.backups.glob(f"*/{note.relative_to(self.tracker)}")).read_bytes(), text)

    def test_a_backups_folder_that_cannot_be_made_stops_before_any_note(self) -> None:
        before = self.hashes()
        full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(files, "make_dir", side_effect=full), self.assertRaises(SystemExit) as stop:
            self.offer()
        said = str(stop.exception.code)
        self.assertIn("could not be made", said)
        self.assertIn("(No space left on device), so no note was changed", said)
        self.assertEqual(self.hashes(), before)

    def test_a_text_that_cannot_be_put_back_is_said_with_where_its_copy_is(self) -> None:
        note = self.second()
        text = note.read_bytes()
        said, before, after = self.stopped(lambda p, _: p == note)
        self.assertIn("could not be put back: it may be empty or cut short", said)
        copy = next(self.backups.glob(f"*/{note.relative_to(self.tracker)}"))
        self.assertIn(ui.short(copy), said)
        self.assertEqual((note.read_bytes(), copy.read_bytes()), (b"", text))
        self.assertEqual(self.changed(before, after), 2)  # that note, and the one before it


class TheTitleLine(unittest.TestCase):
    def test_it_counts_only_as_the_first_line_after_the_properties(self) -> None:
        cases: dict[str, Any] = {
            "# T\n\nx\n": "x\n",
            "---\na: b\n---\n\n# T\n\nx\n": "---\na: b\n---\n\nx\n",
            "---\n---\n# T\nx\n": "---\n---\nx\n",
            "# T": "",
            "# T\n\n\nx\n": "\nx\n",
            "x\n# T\n": None,
            "---\na: b\n\n# T\n": None,
            "# T and more\n": None,
            "## T\n": None,
        }
        for text, after in cases.items():
            with self.subTest(text):
                self.assertEqual(roles.without_title(text, "# T"), text if after is None else after)
