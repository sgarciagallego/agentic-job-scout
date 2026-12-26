"""Tests for the 5.0.0 rename of the status Generate to To draft (rename.py; decision 0009).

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
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import cli, draft, files, init, names, notify, relocate, rename, restructure, tracker, watch

from .support import CFG, only_in_cloud, vault_hashes, wait_for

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
        self.state: dict[str, Any] = {}  # watch.json, kept across a watcher's restart as the file would be
        patches: list[Any] = [mock.patch.object(rename, "BACKUPS", self.backups)]
        for module in (rename, watch):
            patches.append(mock.patch.object(module, "load_state", self.load))
            patches.append(mock.patch.object(module, "save_state", self.save))
        for patch in patches:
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

    def load(self, name: str, default: dict[str, Any]) -> dict[str, Any]:
        return dict(self.state.get(name) or default)

    def save(self, name: str, data: dict[str, Any]) -> None:
        self.state[name] = dict(data)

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
        views = {".obsidian/snippets/job-tracker.css", ".obsidian/types.json"}
        views |= {f"Job Search/{tracker.BASE}", f"Job Search/{tracker.VALUES}"}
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

        # Every backup in the same second: the first must be kept all the same
        clock = self.enterContext(mock.patch.object(rename, "datetime"))
        clock.now.return_value = datetime(2027, 1, 4, 9, 0, 0)
        with mock.patch.object(draft, "set_status", side_effect=stopped_second), self.assertRaises(KeyboardInterrupt):
            rename.apply(self.cfg)
        self.assertEqual(rename.pending(self.cfg), [self.old[1]])
        self.assertTrue(rename.old_board(self.cfg))  # the views come after the notes
        self.assertTrue(rename.pending_step(self.cfg))  # so the step is still to do, and the next run finishes it
        second = rename.backup(self.cfg)
        done = rename.apply(self.cfg)
        self.assertEqual(done.renamed, [self.old[1]])
        self.assertEqual(rename.pending(self.cfg), [])
        self.assertFalse(rename.old_board(self.cfg))
        self.assertFalse(rename.pending_step(self.cfg))
        assert done.backup is not None
        self.assertNotEqual(done.backup, second)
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
            mock.patch.object(init, "_said", set()),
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
        self.assertEqual(said.count(tracker.ELSEWHERE), 1)  # the note with every status was written with the views

    def test_a_note_of_your_own_by_the_name_of_the_status_note_needs_nothing_on_other_devices(self) -> None:
        (self.cfg["tracker_dir"] / tracker.VALUES).write_text("Mine\n", encoding="utf-8")
        _, said = self.step(d=False, answer=True)
        self.assertIn("written again with the new column", said)
        self.assertNotIn(tracker.ELSEWHERE, said)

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
            "Your vault still uses a status this version renamed.\n"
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
            mock.patch.object(rename, "pending_step", wraps=rename.pending_step) as looked,
        ):
            self.assertTrue(w.waiting_for_init())
            w.recover_owed = True  # as watch() does when it starts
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
            mock.patch.object(
                watch.Watcher, "new_settings"
            ),  # else the first look takes the vault of tests/config.toml
            self.assertRaises(SystemExit) as stop,
        ):
            watch.main()
        self.assertEqual(stop.exception.code, rename.message())
        self.drafted.assert_not_called()

    def test_drafts_already_started_are_reported_and_once_stops_when_init_gains_work(self) -> None:
        rename.apply(self.cfg)
        for index in self.roles.glob("*/Index.md"):
            os.utime(index, (time.time() - 60, time.time() - 60))
        gate = threading.Event()

        def drafts(*_: Any) -> draft.Outcome:
            wait_for(gate)
            return draft.Outcome()

        self.drafted.side_effect = drafts
        w = self.watcher()
        self.addCleanup(gate.set)
        w.look()  # drafts start for the cards at To draft, and are still going
        self.assertTrue(w.drafting)
        (self.roles / "Acme" / "Research.md").write_text("old", encoding="utf-8")  # a note restored from a backup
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
        self.assertFalse([c for c in saved.call_args_list if "last_run" in c.args[1]])  # still due once init has run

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


class BothSaveWatchJson(Vault):
    """init renames beside a watcher that runs. Both change watch.json, and neither loses what the other saved in it."""

    def once_read(self, module: Any, other: Callable[[], object]) -> threading.Thread:
        """Start `other` when `module` has read watch.json and is about to write it, with the time to go first."""
        thread = threading.Thread(target=other)

        def save(name: str, data: dict[str, Any]) -> None:
            thread.start()
            thread.join(0.5)  # it ends in this time, unless it waits for its turn
            self.save(name, data)

        patch = mock.patch.object(module, "save_state", save)
        patch.start()
        self.addCleanup(patch.stop)
        return thread

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        self.addCleanup(w.pool.shutdown)
        self.addCleanup(w.add_pool.shutdown)
        return w

    def test_init_keeps_what_the_watcher_saves_meanwhile(self) -> None:
        w = self.watcher()
        thread = self.once_read(rename, lambda: w.save(cut_drafts=["Crux"]))
        rename.apply(self.cfg)
        thread.join()
        self.assertEqual(self.state["watch.json"], {"from_old": {"Acme": "", "Bolt": ""}, "cut_drafts": ["Crux"]})

    def test_the_watcher_keeps_what_init_saves_meanwhile(self) -> None:
        w = self.watcher()
        thread = self.once_read(watch, lambda: rename.apply(self.cfg))
        w.save(cut_drafts=["Crux"])
        thread.join()
        self.assertEqual(self.state["watch.json"], {"from_old": {"Acme": "", "Bolt": ""}, "cut_drafts": ["Crux"]})


class PendingRule(Vault):
    """What makes init's step still to do: the tracker's views, or, in a vault without this version's views, the notes."""

    def test_views_naming_the_old_status_make_it_pending_even_with_no_note_at_it(self) -> None:
        for index in self.old:
            draft.set_status(index, NEW, only_from=rename.old_status(index))
        self.assertTrue(rename.pending_step(self.cfg))

    def test_once_the_views_are_this_versions_a_stray_card_never_makes_it_pending(self) -> None:
        rename.apply(self.cfg)
        self.role("Late", OLD)
        with mock.patch.object(rename, "pending", side_effect=AssertionError("read the notes")):
            self.assertFalse(rename.pending_step(self.cfg))  # one or two small files, and no note, are read

    def test_without_views_the_notes_decide_and_init_ends_it(self) -> None:
        for path in tracker.paths(self.cfg):
            path.unlink()
        self.assertTrue(rename.pending_step(self.cfg))
        done = rename.apply(self.cfg)
        self.assertFalse(done.board)
        self.assertFalse(tracker.paths(self.cfg)[0].exists())  # views you never had are not made
        self.assertFalse(rename.pending_step(self.cfg))

    def test_a_base_edited_by_hand_to_name_neither_is_decided_by_the_snippet_or_the_notes(self) -> None:
        base, css, _ = tracker.paths(self.cfg)
        files.write_text(base, "views: []\n")  # your own, naming no status
        self.assertTrue(rename.pending_step(self.cfg))  # the snippet still has the old colour
        css.unlink()
        self.assertTrue(rename.pending_step(self.cfg))  # no mark of this version, and notes at the old name
        rename.apply(self.cfg)
        self.assertEqual(self.text(base), "views: []\n")  # left as you made it
        self.assertFalse(rename.pending_step(self.cfg))

    def test_the_current_name_of_a_status(self) -> None:
        self.assertEqual(names.current(OLD), NEW)
        self.assertEqual(names.current(names.APPLIED), names.APPLIED)


class StaleDevice(Vault):
    """After the move, a card at the old name came from a device that has not synced the board: repaired, drafted once."""

    def setUp(self) -> None:
        super().setUp()
        rename.apply(self.cfg)
        self.late = self.role("Late", OLD)
        self.t = 0.0
        self.drafted = mock.Mock(side_effect=self.ends_ready)
        for patch in (
            mock.patch.object(draft, "generate", self.drafted),
            mock.patch.object(watch, "calls_resume_at", return_value=0.0),
            mock.patch.object(watch, "write_watcher_status"),
            mock.patch.object(notify, "send"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        for index in self.roles.glob("*/Index.md"):
            self.settle(index)

    def ends_ready(self, _cfg: dict[str, Any], folder: Path) -> draft.Outcome:
        """The draft's own last write, as draft.generate makes it: Ready to apply, only from Drafting."""
        draft.set_status(folder / "Index.md", names.READY_TO_APPLY, only_from=names.DRAFTING)
        return draft.Outcome()

    def settle(self, index: Path) -> None:
        os.utime(index, (time.time() - 60, time.time() - 60))

    def watcher(self) -> watch.Watcher:
        w = watch.Watcher(self.cfg)
        w.clock = lambda: self.t
        self.addCleanup(w.pool.shutdown, True)
        self.addCleanup(w.add_pool.shutdown)
        return w

    def look(self, w: watch.Watcher) -> None:
        """One look, then every draft it started ends and is reported, and every note has settled."""
        w.look()
        for future in list(w.drafting.values()):
            future.result()
        w.finished()
        for index in self.roles.glob("*/Index.md"):
            self.settle(index)

    def drafts_of(self, name: str) -> int:
        return sum(c.args[1].name == name for c in self.drafted.call_args_list)

    def test_it_is_renamed_in_its_status_line_alone_said_once_and_drafted_once(self) -> None:
        before, w = self.text(self.late), self.watcher()
        with self.assertLogs("watch", "INFO") as logs:
            self.look(w)
        self.assertEqual(self.text(self.late), before.replace(f"status: {OLD}", f'status: "{NEW}"'))
        said = [line for line in logs.output if "has not synced the board" in line]
        self.assertEqual(len(said), 1)
        self.assertIn("Late was at Generate", said[0])
        for _ in range(3):
            self.look(w)
        self.assertEqual(self.drafts_of("Late"), 1)
        self.assertIn(f'status: "{names.READY_TO_APPLY}"', self.text(self.late))
        sent = notify.send.call_args_list  # type: ignore[attr-defined]
        faults = [c.args[2] for c in sent if c.kwargs.get("about") != names.DRAFTS]  # not that its draft is ready
        self.assertFalse([text for text in faults if "Late" in text], faults)

    def test_no_command_stops_for_it(self) -> None:
        with mock.patch.object(rename, "config", return_value=self.cfg):
            self.assertFalse(rename.pending_now())
        self.assertEqual(watch.init_first(self.cfg), "")

    def test_a_card_you_move_before_the_repair_lands_stays_where_you_put_it(self) -> None:
        real = draft.set_status

        def moved_first(index: Path, new: str, only_from: str, **kw: Any) -> bool:
            if index == self.late and only_from == OLD:
                files.write_text(index, self.text(index).replace(f"status: {OLD}", f'status: "{names.APPLIED}"'))
            return real(index, new, only_from=only_from, **kw)

        with mock.patch.object(draft, "set_status", side_effect=moved_first):
            w = self.watcher()
            for _ in range(3):
                self.look(w)
        self.assertIn(f'status: "{names.APPLIED}"', self.text(self.late))
        self.assertEqual(self.drafts_of("Late"), 0)

    def test_the_old_name_written_again_after_the_draft_puts_it_back_where_the_draft_left_it(self) -> None:
        w = self.watcher()
        for _ in range(3):
            self.look(w)
        files.write_text(self.late, self.text(self.late).replace(f'"{names.READY_TO_APPLY}"', OLD))  # the echo
        self.settle(self.late)
        with self.assertLogs("watch", "INFO") as logs:
            for _ in range(3):
                self.look(w)
        self.assertEqual(self.drafts_of("Late"), 1)
        self.assertIn(f'status: "{names.READY_TO_APPLY}"', self.text(self.late))
        self.assertIn(f"drafted already, so it is back in {names.READY_TO_APPLY}", "\n".join(logs.output))

    def test_the_old_name_written_during_the_draft_is_drafted_once_and_ends_where_the_draft_did(self) -> None:
        gate, real = threading.Event(), self.ends_ready

        def slow(cfg: dict[str, Any], folder: Path) -> draft.Outcome:
            if folder.name == "Late":  # every other card ends at once
                wait_for(gate)
            return real(cfg, folder)  # its last write finds the old name, and is left out

        self.drafted.side_effect = slow
        w = self.watcher()
        self.addCleanup(gate.set)
        self.look(w)  # renamed
        w.look()  # drafting starts, and is still going
        self.assertIn("Late", w.drafting)
        files.write_text(self.late, self.text(self.late).replace(f'"{names.DRAFTING}"', OLD))  # the echo
        self.settle(self.late)
        w.look()  # left alone while it is drafted
        self.assertIn(f"status: {OLD}", self.text(self.late))
        gate.set()
        for _ in range(3):
            self.look(w)
        self.assertEqual(self.drafts_of("Late"), 1)
        self.assertIn(f'status: "{names.READY_TO_APPLY}"', self.text(self.late))

    def test_a_restart_keeps_what_it_knows_so_an_echo_is_never_drafted_again(self) -> None:
        w = self.watcher()
        self.look(w)  # renamed, and remembered
        restarted = self.watcher()  # the service restarts
        restarted.recover()
        for _ in range(2):
            self.look(restarted)
        self.assertEqual(self.drafts_of("Late"), 1)
        files.write_text(self.late, self.text(self.late).replace(f'"{names.READY_TO_APPLY}"', OLD))
        self.settle(self.late)
        again = self.watcher()
        again.recover()
        for _ in range(2):
            self.look(again)
        self.assertEqual(self.drafts_of("Late"), 1)
        self.assertIn(f'status: "{names.READY_TO_APPLY}"', self.text(self.late))

    def test_a_card_moved_to_to_draft_on_purpose_later_is_drafted_again(self) -> None:
        w = self.watcher()
        for _ in range(3):
            self.look(w)
        draft.set_status(self.late, NEW, only_from=names.READY_TO_APPLY)  # you, on an up-to-date device
        self.settle(self.late)
        for _ in range(2):
            self.look(w)
        self.assertEqual(self.drafts_of("Late"), 2)

    def test_init_run_later_still_renames_it(self) -> None:
        done = rename.apply(self.cfg)
        self.assertEqual(done.renamed, [self.late])
        self.assertFalse(done.board)

    def test_a_card_init_renamed_is_never_drafted_twice_when_its_old_name_comes_back(self) -> None:
        acme = self.old[0]
        w = self.watcher()
        for _ in range(3):
            self.look(w)
        self.assertEqual(self.drafts_of("Acme"), 1)
        files.write_text(acme, self.text(acme).replace(f'"{names.READY_TO_APPLY}"', OLD))  # the device that set it
        self.settle(acme)
        for _ in range(3):
            self.look(w)
        self.assertEqual(self.drafts_of("Acme"), 1)
        self.assertIn(f'status: "{names.READY_TO_APPLY}"', self.text(acme))

    def test_an_echo_brings_the_card_back_to_where_you_last_moved_it(self) -> None:
        w = self.watcher()
        for _ in range(3):
            self.look(w)
        draft.set_status(self.late, names.APPLIED, only_from=names.READY_TO_APPLY)  # you
        self.settle(self.late)
        self.look(w)
        files.write_text(self.late, self.text(self.late).replace(f'"{names.APPLIED}"', OLD))  # the echo
        self.settle(self.late)
        for _ in range(2):
            self.look(w)
        self.assertIn(f'status: "{names.APPLIED}"', self.text(self.late))
        self.assertEqual(self.drafts_of("Late"), 1)


class InitKeepsTheViewsForTheRename(Vault):
    """Before you agree to the rename, init writes no view of this version: that would mark the step done."""

    def test_the_convert_step_leaves_the_views_while_the_rename_waits(self) -> None:
        with (
            mock.patch.object(restructure, "pending", return_value=[self.roles / "Acme"]),
            mock.patch.object(restructure, "apply", return_value=(None, 1, 0)),
            mock.patch.object(init, "yes", return_value=True),
            mock.patch("subprocess.run") as started,
            contextlib.redirect_stderr(io.StringIO()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            init.convert_role_notes(self.cfg, False)
            init.offer_tracker_views(self.cfg, False)
        started.assert_not_called()
        self.assertTrue(rename.pending_step(self.cfg))


class CloudNotesAndInit(unittest.TestCase):
    """The checks for init's work leave a note in the cloud unread, and init stops rather than back up without it."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.roles = Path(self.tmp.name) / "Roles"
        self.cfg = CFG | {"roles_dir": self.roles}

    def note(self, name: str, text: str) -> Path:
        index = self.roles / name / "Index.md"
        index.parent.mkdir(parents=True)
        index.write_text(text, encoding="utf-8")
        return index

    def test_the_watcher_s_checks_for_init_every_minute_leave_a_note_only_in_the_cloud_unread(self) -> None:
        renamed = self.note("Acme", "---\nstatus: Generate\n---\n")
        older = self.note("Bolt", "---\nskills_fit: High\n---\n")
        with only_in_cloud({renamed, older}) as read:
            self.assertEqual(rename.pending(self.cfg, skip_cloud=True), [])
            self.assertFalse(rename.pending_step(self.cfg, skip_cloud=True))
            self.assertEqual(restructure.pending(self.cfg, skip_cloud=True), [])
            self.assertEqual(watch.init_first(self.cfg), "")
        self.assertEqual(read, [])
        self.assertEqual(rename.pending(self.cfg, skip_cloud=True), [renamed])  # once downloaded, it is found
        self.assertEqual([d.name for d in restructure.pending(self.cfg, skip_cloud=True)], ["Bolt"])

    def test_a_command_s_check_for_init_stops_naming_a_note_the_system_will_not_download(self) -> None:
        renamed = self.note("Acme", "---\nstatus: Generate\n---\n")
        older = self.note("Bolt", "---\nskills_fit: High\n---\n")
        for cloud, check in (
            (renamed, lambda: rename.pending(self.cfg)),
            (renamed, rename.pending_now),
            (older, lambda: restructure.pending(self.cfg)),
            (older, restructure.pending_now),
        ):
            with (
                self.subTest(check=check),
                only_in_cloud({cloud}),
                mock.patch.object(rename, "config", return_value=self.cfg),
                mock.patch.object(restructure, "config", return_value=self.cfg),
                self.assertRaises(files.InCloud) as stop,
            ):
                check()
            self.assertIn(str(cloud), str(stop.exception.code))

    def test_init_stops_naming_the_note_when_every_note_to_rename_is_only_in_the_cloud(self) -> None:
        cloud = self.note("Acme", "---\nstatus: Generate\n---\n")
        before = vault_hashes(self.roles)
        with only_in_cloud({cloud}), mock.patch.object(rename, "backup") as backup, self.assertRaises(files.InCloud):
            init.rename_statuses(self.cfg, d=False, force=True)
        backup.assert_not_called()
        self.assertEqual(vault_hashes(self.roles), before)

    def test_init_stops_before_backing_up_while_a_role_note_is_only_in_the_cloud(self) -> None:
        self.note("Acme", "---\nstatus: Generate\n---\n")
        cloud = self.roles / "Card.md"
        cloud.write_text("---\nstatus: To add\n---\n", encoding="utf-8")
        before = vault_hashes(self.roles)
        with (
            only_in_cloud({cloud}),
            mock.patch.object(rename, "backup") as backup,
            self.assertRaises(SystemExit) as stop,
        ):
            init.rename_statuses(self.cfg, d=False, force=True)
        backup.assert_not_called()
        self.assertIn("1 of your role notes", str(stop.exception.code))
        self.assertIn(files.IN_THE_CLOUD, str(stop.exception.code))
        self.assertEqual(vault_hashes(self.roles), before)
