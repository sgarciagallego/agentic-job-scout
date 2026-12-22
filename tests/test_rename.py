"""Tests for the 5.0.0 rename of the status Generate to To draft (rename.py; decision 0012, section 16).

Each test builds a fictional vault in a temporary folder: a role at every status, two at Generate,
an archived role and a card you add at Generate, and the tracker's views as 4.x wrote them.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import cli, draft, files, init, names, notify, relocate, rename, restructure, tracker, watch

from .support import CFG, vault_hashes

OLD, NEW = "Generate", "To draft"
INDEX = """---
company: "{name}"
role: "Engineer"
status: {status}
skills: "High"
location: "Remote, UK"
---

# {name}: Engineer

## Summary

A role at {name}. My notes say Generate is a word I use too.
"""


def old_base(cfg: dict[str, Any]) -> str:
    """The base file as 4.x wrote it: the same views, with the column called Generate."""
    return tracker.base_for(cfg).replace(json.dumps(NEW), json.dumps(OLD)).replace(f'\\"{NEW}\\"', f'\\"{OLD}\\"')


def old_css() -> str:
    """The CSS snippet as 4.x wrote it."""
    css = files.find(f"templates/{tracker.CSS}").read_text(encoding="utf-8")
    return css.replace(names.status_class(NEW), names.status_class(OLD))


class Vault(unittest.TestCase):
    """A fictional vault with notes at every status and 4.x's tracker views, and the backups beside it."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        vault = self.root / "vault"
        self.cfg = CFG | {
            "vault": str(vault),
            "tracker_dir": vault / "Job Search",
            "roles_dir": vault / "Job Search" / "Roles",
            "roles_folder": "Job Search/Roles",
        }
        self.roles: Path = self.cfg["roles_dir"]
        self.backups = self.root / "backups"
        patch = mock.patch.object(rename, "BACKUPS", self.backups)
        patch.start()
        self.addCleanup(patch.stop)
        for status in [*names.STATUSES, names.ADDED]:
            self.role(f"At {status}", f'"{status}"')
        self.old = [self.role("Acme", OLD), self.role("Bolt", f'"{OLD}"')]  # typed in Obsidian, and as rolecrawl writes
        self.role("Near", '"Generated"')  # not the old name exactly: left alone
        archived = self.cfg["tracker_dir"] / "Archive" / "Kept"
        archived.mkdir(parents=True)
        files.write_text(archived / "Index.md", INDEX.format(name="Kept", status=OLD))
        files.write_text(self.roles / "Untitled.md", f"---\nstatus: {OLD}\nadvert: \n---\n")  # a card you add
        base, css, types = tracker.paths(self.cfg)
        files.write_text(base, old_base(self.cfg))
        css.parent.mkdir(parents=True)
        files.write_text(css, old_css())
        files.write_text(types, json.dumps({"types": {"mine": "text"}}, indent=2))

    def role(self, name: str, status: str) -> Path:
        index: Path = self.roles / name / "Index.md"
        index.parent.mkdir(parents=True)
        files.write_text(index, INDEX.format(name=name, status=status))
        return index

    def vault(self) -> dict[str, str]:
        return vault_hashes(Path(self.cfg["vault"]))

    def text(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")


class RenameStatuses(Vault):
    def test_only_the_notes_at_the_old_status_change_and_each_in_its_status_line_alone(self) -> None:
        before = {p: self.text(p) for p in self.old}
        hashes = self.vault()
        done = rename.apply(self.cfg)
        changed = {k for k, v in self.vault().items() if hashes.get(k) != v}
        views = {".obsidian/snippets/job-tracker.css", ".obsidian/types.json", f"Job Search/{tracker.BASE}"}
        self.assertEqual(changed, {"Job Search/Roles/Acme/Index.md", "Job Search/Roles/Bolt/Index.md"} | views)
        self.assertEqual(done.renamed, self.old)
        for path, was in before.items():
            gone = set(was.splitlines()) - set(self.text(path).splitlines())
            came = set(self.text(path).splitlines()) - set(was.splitlines())
            self.assertEqual(len(gone), 1)
            self.assertTrue(gone.pop().startswith("status: "))
            self.assertEqual(came, {f'status: "{NEW}"'})
            self.assertEqual(len(was.splitlines()), len(self.text(path).splitlines()))

    def test_the_backup_holds_the_roles_folder_and_the_tracker_views_as_they_were(self) -> None:
        roles = vault_hashes(self.roles)
        base, css, types = (self.text(p) for p in tracker.paths(self.cfg))
        done = rename.apply(self.cfg)
        assert done.backup is not None
        self.assertEqual(done.backup.parent, self.backups)
        self.assertTrue(done.backup.name.startswith("rename-statuses-"))
        self.assertEqual(vault_hashes(done.backup / "Roles"), roles)
        self.assertEqual(self.text(done.backup / tracker.BASE), base)
        self.assertEqual(self.text(done.backup / tracker.CSS), css)
        self.assertEqual(self.text(done.backup / "types.json"), types)

    def test_the_views_are_written_again_with_the_new_column_and_your_own_types_kept(self) -> None:
        rename.apply(self.cfg)
        base, css, types = tracker.paths(self.cfg)
        self.assertEqual(self.text(base), tracker.base_for(self.cfg))
        self.assertIn(names.status_class(NEW), self.text(css))
        self.assertEqual(json.loads(self.text(types))["types"]["mine"], "text")
        self.assertFalse(rename.old_board(self.cfg))

    def test_a_card_moved_between_listing_and_writing_stays_where_you_put_it(self) -> None:
        real, acme = draft.set_status, self.old[0]

        def moved_first(index: Path, new: str, only_from: str, **kw: Any) -> bool:
            if index == acme:  # you drag it to Applied on another device, just before the write
                files.write_text(index, self.text(index).replace(f"status: {OLD}", f'status: "{names.APPLIED}"'))
            return real(index, new, only_from=only_from, **kw)

        with mock.patch.object(draft, "set_status", side_effect=moved_first):
            done = rename.apply(self.cfg)
        self.assertEqual(done.left, [acme])
        self.assertEqual(done.renamed, [self.old[1]])
        self.assertIn(f'status: "{names.APPLIED}"', self.text(acme))
        self.assertEqual(rename.pending(self.cfg), [])

    def test_a_note_gone_before_its_turn_is_listed_as_left(self) -> None:
        real, acme = draft.set_status, self.old[0]

        def gone_first(index: Path, new: str, only_from: str, **kw: Any) -> bool:
            if index == acme:
                shutil.rmtree(index.parent)  # archived on another device meanwhile
            return real(index, new, only_from=only_from, **kw)

        with mock.patch.object(draft, "set_status", side_effect=gone_first):
            done = rename.apply(self.cfg)
        self.assertEqual(done.left, [acme])
        self.assertFalse(acme.parent.exists())  # never made again

    def test_a_second_run_changes_nothing_and_keeps_no_second_backup(self) -> None:
        rename.apply(self.cfg)
        hashes, backups = self.vault(), sorted(self.backups.iterdir())
        self.assertEqual(rename.apply(self.cfg), rename.Done())
        self.assertEqual(self.vault(), hashes)
        self.assertEqual(sorted(self.backups.iterdir()), backups)

    def test_an_interrupted_run_is_finished_by_the_next_and_the_first_backup_kept(self) -> None:
        real, calls, roles = draft.set_status, [], vault_hashes(self.roles)

        def stopped_second(index: Path, new: str, only_from: str, **kw: Any) -> bool:
            calls.append(index)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real(index, new, only_from=only_from, **kw)

        with mock.patch.object(draft, "set_status", side_effect=stopped_second), self.assertRaises(KeyboardInterrupt):
            rename.apply(self.cfg)
        self.assertEqual(rename.pending(self.cfg), [self.old[1]])
        self.assertTrue(rename.old_board(self.cfg))  # the views come after the notes
        with mock.patch.object(rename, "datetime") as clock:  # the same second as the first run
            clock.now.return_value = datetime(2027, 1, 4, 9, 0, 0)
            first = rename.backup(self.cfg)
            done = rename.apply(self.cfg)
        self.assertEqual(done.renamed, [self.old[1]])
        self.assertEqual(rename.pending(self.cfg), [])
        self.assertFalse(rename.old_board(self.cfg))
        assert done.backup is not None
        self.assertNotEqual(done.backup, first)
        oldest = min(self.backups.iterdir())
        self.assertEqual(vault_hashes(oldest / "Roles"), roles)

    def test_a_board_edited_by_hand_is_kept_in_the_backup_before_it_is_written_again(self) -> None:
        base = tracker.paths(self.cfg)[0]
        mine = self.text(base) + "# a view of my own\n"
        files.write_text(base, mine)
        done = rename.apply(self.cfg)
        assert done.backup is not None
        self.assertEqual(self.text(done.backup / tracker.BASE), mine)
        self.assertEqual(self.text(base), tracker.base_for(self.cfg))

    def test_a_board_that_no_longer_names_the_old_column_is_left_alone(self) -> None:
        base, css, _ = tracker.paths(self.cfg)
        files.write_text(base, tracker.base_for(self.cfg) + "# my own edit\n")
        files.write_text(css, old_css().replace(names.status_class(OLD), names.status_class(NEW)))
        before = self.text(base)
        done = rename.apply(self.cfg)
        self.assertFalse(done.board)
        self.assertEqual(self.text(base), before)

    def test_with_nothing_to_rename_nothing_is_written_and_no_backup_kept(self) -> None:
        for index in self.old:
            draft.set_status(index, NEW, only_from=rename.old_status(index))
        tracker.write(self.cfg)
        hashes = self.vault()
        self.assertEqual(rename.apply(self.cfg), rename.Done())
        self.assertEqual(self.vault(), hashes)
        self.assertFalse(self.backups.exists())

    def test_the_old_name_is_no_status_or_colour_any_more(self) -> None:
        for old, new in names.RENAMED.items():
            self.assertNotIn(old, names.STATUSES)
            self.assertIn(new, names.STATUSES)
            self.assertNotIn(names.status_class(old), old_css().replace(names.status_class(OLD), ""))


class InitStep(Vault):
    """What init asks, and what --defaults, --no-input and --force do."""

    def step(self, d: bool, force: bool = False, answer: bool = True) -> tuple[mock.Mock, str]:
        err = io.StringIO()
        asked = mock.Mock(return_value=answer)
        with (
            mock.patch.object(init, "yes", asked),
            mock.patch.dict(os.environ, {"NO_COLOR": "1", "ROLECRAWL_PROGRAM": "rolecrawl"}),
            contextlib.redirect_stderr(err),
            contextlib.redirect_stdout(err),
        ):
            init.rename_statuses(self.cfg, d, force)
        return asked, " ".join(err.getvalue().split())  # as one line: the terminal's width wraps it

    def test_it_lists_each_note_and_the_views_then_asks_before_changing_anything(self) -> None:
        hashes = self.vault()
        asked, said = self.step(d=False, answer=False)
        asked.assert_called_once_with("Rename it now?", False, default=True)
        for name in ("Acme", "Bolt"):
            self.assertIn(f"{name}: its status, and nothing else in the note", said)
        self.assertIn("The tracker views", said)
        self.assertIn("Nothing changed. Run rolecrawl init again when you are ready", said)
        self.assertEqual(self.vault(), hashes)
        self.assertFalse(self.backups.exists())

    def test_yes_backs_up_renames_and_says_to_restart_the_watcher(self) -> None:
        _, said = self.step(d=False, answer=True)
        self.assertEqual(rename.pending(self.cfg), [])
        self.assertIn("Backed up the Roles folder and the tracker views to", said)
        self.assertIn("Renamed the status of 2 roles", said)
        self.assertIn("Run rolecrawl schedule next, so the watcher restarts on this version.", said)

    def test_defaults_and_no_input_change_nothing_without_force(self) -> None:
        hashes = self.vault()
        asked, said = self.step(d=True)
        asked.assert_not_called()
        self.assertIn("or rolecrawl init --force from a script", said)
        self.assertEqual(self.vault(), hashes)

    def test_force_renames_without_asking(self) -> None:
        asked, _ = self.step(d=True, force=True)
        asked.assert_not_called()
        self.assertEqual(rename.pending(self.cfg), [])

    def test_a_card_that_reaches_the_old_name_while_it_runs_is_named_for_another_run(self) -> None:
        real = draft.set_status

        def late(index: Path, new: str, only_from: str, **kw: Any) -> bool:
            if not (self.roles / "Late").exists():  # a device that had not synced the new board yet
                self.role("Late", OLD)
            return real(index, new, only_from=only_from, **kw)

        with mock.patch.object(draft, "set_status", side_effect=late):
            _, said = self.step(d=False, answer=True)
        self.assertIn("A card reached an old status while this ran", said)
        self.assertEqual([p.parent.name for p in rename.pending(self.cfg)], ["Late"])


class OtherCommandsWait(Vault):
    """Every command but init stops while a note has the old status; the watcher waits instead."""

    def start(self, name: str, env: dict[str, str] | None = None) -> mock.Mock:
        """What cli.run started for `name`; it raises SystemExit when the command stops first."""
        started = mock.Mock()
        with (
            mock.patch.object(relocate, "pending", return_value=False),
            mock.patch.object(restructure, "pending_now", return_value=False),
            mock.patch.object(rename, "config", return_value=self.cfg),
            mock.patch("importlib.import_module", return_value=mock.Mock(main=started)),
            mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl", **(env or {})}),
            mock.patch("sys.argv", ["rolecrawl"]),
        ):
            cli.run(name, name, "main", [])
        return started

    def test_run_stops_saying_what_to_run_and_changes_nothing(self) -> None:
        hashes = self.vault()
        with (
            mock.patch.object(relocate, "pending", return_value=False),
            mock.patch.object(restructure, "pending_now", return_value=False),
            mock.patch.object(rename, "config", return_value=self.cfg),
            mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl"}),
            mock.patch("importlib.import_module") as started,
            self.assertRaises(SystemExit) as stop,
        ):
            cli.run("run", "run", "main", [])
        started.assert_not_called()
        self.assertEqual(
            stop.exception.code,
            "Some role notes have a status this version renamed.\n"
            "Run rolecrawl init to rename the Generate column to To draft (it backs up first and asks). "
            "Nothing was changed.",
        )
        self.assertEqual(self.vault(), hashes)

    def test_init_and_watch_still_start(self) -> None:
        for name in ("init", "watch"):
            with self.subTest(command=name):
                self.start(name).assert_called_once()

    def test_migrate_and_tracker_start_only_as_steps_of_init(self) -> None:
        for name in ("migrate", "tracker"):
            with self.subTest(command=name):
                with self.assertRaises(SystemExit):
                    self.start(name)
                self.start(name, {rename.FROM_INIT: "1"}).assert_called_once()

    def test_init_marks_the_commands_it_starts(self) -> None:
        with mock.patch.object(files, "command", return_value=(["rolecrawl", "tracker"], {"PATH": "/bin"})):
            self.assertEqual(init.command("tracker")[1], {"PATH": "/bin", rename.FROM_INIT: "1"})

    def test_the_watcher_starts_while_role_notes_wait_for_conversion(self) -> None:
        with mock.patch.object(restructure, "pending_now", return_value=True):
            started = mock.Mock()
            with (
                mock.patch.object(relocate, "pending", return_value=False),
                mock.patch.object(rename, "pending_now", return_value=False),
                mock.patch("importlib.import_module", return_value=mock.Mock(main=started)),
                mock.patch.dict(os.environ, {"ROLECRAWL_PROGRAM": "rolecrawl"}),
                mock.patch("sys.argv", ["rolecrawl"]),
            ):
                cli.run("watch", "watch", "main", [])
            started.assert_called_once()

    def test_once_renamed_every_command_starts(self) -> None:
        rename.apply(self.cfg)
        self.start("run").assert_called_once()


class WatcherWaits(Vault):
    """The watcher started while the rename is pending: it waits, says so once, then carries on by itself."""

    def setUp(self) -> None:
        super().setUp()
        self.queued = self.role("Queued", f'"{NEW}"')  # already at To draft: drafted once init has run
        self.left = self.role("Left", f'"{names.DRAFTING}"')  # left by a watcher that stopped mid-draft
        long_ago = time.time() - 60
        for index in self.roles.glob("*/Index.md"):
            os.utime(index, (long_ago, long_ago))
        self.t = 0.0
        self.drafted = mock.Mock(return_value=draft.Outcome())
        for patch in (
            mock.patch.object(draft, "generate", self.drafted),
            mock.patch.object(watch, "calls_resume_at", return_value=0.0),
            mock.patch.object(notify, "send"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        w.clock = lambda: self.t
        self.addCleanup(w.pool.shutdown, True)
        self.addCleanup(w.add_pool.shutdown)
        return w

    def drain(self, w: watch.Watcher) -> None:
        for future in list(w.drafting.values()):
            future.result()
        w.finished()

    def test_it_acts_on_no_card_says_so_once_then_drafts_each_card_once_after_init(self) -> None:
        w = self.watcher()
        roles = vault_hashes(self.roles)
        with (
            self.assertLogs("watch", "INFO") as logs,
            mock.patch.object(rename, "pending", wraps=rename.pending) as looked,
        ):
            self.assertTrue(w.waiting_for_init())
            w.recover_owed = True  # as main does when it starts waiting
            for _ in range(5):
                self.assertTrue(w.look())  # a clean look: the container's health check stays green
                self.t += 10
            self.assertEqual(looked.call_count, 1)  # once a minute, not every look
            self.t += watch.INIT_EVERY
            w.look()
            self.assertEqual(looked.call_count, 2)
        self.drafted.assert_not_called()
        self.assertEqual(vault_hashes(self.roles), roles)
        waits = [line for line in logs.output if "waiting, acting on no card" in line]
        self.assertEqual(len(waits), 1)
        self.assertIn("rolecrawl init to rename the Generate column to To draft", waits[0])
        status = (self.cfg["tracker_dir"] / "Status.md").read_text(encoding="utf-8")
        self.assertIn("rename the Generate column to To draft", status)

        rename.apply(self.cfg)  # you run init
        for index in self.roles.glob("*/Index.md"):
            os.utime(index, (time.time() - 60, time.time() - 60))
        self.t += watch.INIT_EVERY
        with self.assertLogs("watch", "INFO") as logs:
            w.look()
            self.drain(w)
            self.t += watch.INIT_EVERY
            for index in self.roles.glob("*/Index.md"):
                os.utime(index, (time.time() - 60, time.time() - 60))
            w.look()
            self.drain(w)
        self.assertIn("init has run", "\n".join(logs.output))
        drafted = sorted(c.args[1].name for c in self.drafted.call_args_list)
        # Each once: those renamed, those at To draft already, and those a stopped watcher left in Drafting.
        self.assertEqual(drafted, ["Acme", "At Drafting", "At To draft", "Bolt", "Left", "Queued"])

    def test_watch_once_stops_saying_what_to_run(self) -> None:
        with (
            mock.patch("sys.argv", ["rolecrawl watch", "--once"]),
            mock.patch.object(watch, "config", return_value=self.cfg),
            mock.patch.object(watch, "setup_logging"),
            mock.patch.object(watch.Watcher, "show"),
            self.assertRaises(SystemExit) as stop,
        ):
            watch.main()
        self.assertEqual(stop.exception.code, rename.message())
        self.drafted.assert_not_called()

    def test_drafts_already_started_are_reported_and_once_stops_when_a_card_turns_old(self) -> None:
        rename.apply(self.cfg)
        for index in self.roles.glob("*/Index.md"):
            os.utime(index, (time.time() - 60, time.time() - 60))
        gate = threading.Event()
        self.drafted.side_effect = lambda *_: gate.wait(5) and draft.Outcome()
        w = self.watcher()
        w.look()  # drafts start for the cards at To draft, and are still going
        self.assertTrue(w.drafting)
        self.role("Late", OLD)  # another device, before it synced the new views
        gate.set()
        for future in list(w.drafting.values()):
            future.result()
        self.t += watch.INIT_EVERY
        self.assertTrue(w.look())
        self.assertEqual(w.drafting, {})  # reported, so --once can stop and Status.md lists nothing
        self.assertTrue(w.idle())
        self.assertTrue(w.for_init)

    def test_no_daily_run_starts_while_init_has_work(self) -> None:
        w = self.watcher()
        with (
            mock.patch.object(w, "due", return_value="2027-01-04 07:00"),
            mock.patch("subprocess.Popen") as started,
            mock.patch.object(watch, "save_state") as saved,
        ):
            w.daily_run()
        started.assert_not_called()
        saved.assert_not_called()  # the slot is still due once init has run

    def test_role_notes_in_the_older_layout_hold_the_watcher_too(self) -> None:
        rename.apply(self.cfg)
        (self.roles / "Acme" / "Research.md").write_text("old", encoding="utf-8")
        w = self.watcher()
        with self.assertLogs("watch", "WARNING") as logs:
            self.assertTrue(w.look())
            w.look()
        self.drafted.assert_not_called()
        self.assertEqual(len(logs.output), 1)
        self.assertIn("init to convert your role notes to the current layout", logs.output[0])
        status = (self.cfg["tracker_dir"] / "Status.md").read_text(encoding="utf-8")
        self.assertIn("convert your role notes", status)

    def test_the_status_note_says_what_init_must_do(self) -> None:
        with mock.patch.object(watch, "write_watcher_status") as wrote:
            w = self.watcher()
            w.look()
        self.assertIn(rename.message(), wrote.call_args.args[3])
