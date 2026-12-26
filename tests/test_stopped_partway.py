"""What a stop, a full disk, a damaged file or somebody typing at the wrong moment must never cost you."""

from __future__ import annotations

import contextlib
import errno
import io
import logging
import os
import stat
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from rolecrawl import (
    ai,
    cards,
    common,
    draft,
    files,
    headings,
    layout,
    liveness,
    llm,
    log_lines,
    publish,
    restructure,
    review,
    roles,
    run,
    spent,
    undo,
    unfinished_notes,
)

from .support import CFG, listing

VERDICT = {"decision": "include", "skills_fit": "High", "open_to_home": "Yes", "reason": "It fits."}
FULL = OSError(errno.ENOSPC, "No space left on device")
INDEX = "---\nstatus: Shortlisted\nadvert: https://jobs.example.com/1\n---\n\n## My notes\n\n"
MINE = "\nTyped while rolecrawl was at work.\n"


class RatingsOfAStoppedRun(unittest.TestCase):
    """A run remembers an advert once its role is on the board. Until then its ratings are kept in a file of their own."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state" / review.KEPT
        self.evidence = Path(tmp.name) / "Evidence.md"
        self.evidence.write_text("Ten years of it.", encoding="utf-8")
        self.cfg = CFG | {"evidence_file": str(self.evidence)}
        self.asked: list[str] = []
        self.stop_at = 99
        patch = mock.patch.object(llm, "verdict", side_effect=self.answer)
        patch.start()
        self.addCleanup(patch.stop)

    def answer(self, _rules: str, prompt: str, _schema: Any, **_: Any) -> dict[str, Any]:
        if len(self.asked) == self.stop_at:
            raise KeyboardInterrupt
        self.asked.append(prompt.split("Company: ")[1].split("\n")[0])
        return dict(VERDICT)

    def rate(self, *companies: str, **changed: Any) -> review.Kept:
        """A run that rates these adverts, one at a time, and is never told that it ended."""
        kept = review.Kept(self.path)
        jobs = [listing(co=co) | changed for co in companies]
        try:
            review.review(jobs, self.cfg, workers=1, kept=kept)
        except KeyboardInterrupt:
            return kept
        self.assertEqual([j["verdict"]["reason"] for j in jobs], ["It fits."] * len(jobs))
        self.assertEqual({j["by"]["ai"] for j in jobs}, {llm.chosen(self.cfg, "review").provider.name})
        return kept

    def test_the_next_run_asks_only_about_the_adverts_that_the_stopped_one_did_not_reach(self) -> None:
        self.stop_at = 2
        self.rate("Acme", "Bolt", "Cog")
        self.stop_at = 99
        kept = self.rate("Acme", "Bolt", "Cog")
        self.assertEqual(self.asked, ["Acme", "Bolt", "Cog"])
        self.assertEqual(kept.again, 2)

    def test_a_rating_is_used_again_only_for_the_very_same_question(self) -> None:
        self.rate("Acme")
        self.rate("Acme", text="The advert was edited.")
        self.evidence.write_text("Eleven years of it.", encoding="utf-8")
        self.rate("Acme")
        self.cfg["review_model"] = "another"
        self.rate("Acme")
        self.cfg["review_effort"] = "max"
        self.rate("Acme")
        self.cfg["salary_floor"] = 1  # the AI is not told this one
        self.rate("Acme")
        self.assertEqual(self.asked, ["Acme"] * 5)

    def test_a_run_that_ended_leaves_no_file(self) -> None:
        self.rate("Acme").end(unwritten=False)
        self.assertFalse(self.path.exists())
        self.rate("Acme")
        self.assertEqual(self.asked, ["Acme", "Acme"])

    def test_with_a_role_that_could_not_be_written_the_ratings_stay(self) -> None:
        self.rate("Acme", "Bolt").end(unwritten=True)
        self.rate("Acme", "Bolt")
        self.assertEqual(self.asked, ["Acme", "Bolt"])

    def test_a_rating_that_no_run_had_a_use_for_goes_after_two_weeks(self) -> None:
        self.rate("Acme", "Bolt")
        for days, again in ((review.KEPT_DAYS, 1), (1, 0)):  # the days add up: the first is the last that keeps it
            later = date.today() + timedelta(days=days if again else review.KEPT_DAYS + 1)
            with mock.patch.object(review, "date", mock.Mock(today=lambda later=later: later)):
                kept = self.rate("Acme")
            self.assertEqual(kept.again, again)
            kept.end(unwritten=again == 1)
        self.assertEqual(self.asked, ["Acme", "Bolt", "Acme"])
        self.assertFalse(self.path.exists())

    def test_a_run_that_reaches_or_sees_only_some_adverts_keeps_the_ratings_of_the_others(self) -> None:
        self.rate("Acme", "Bolt", "Cog")
        self.rate("Acme").end(unwritten=False)
        self.rate("Bolt", "Cog").end(unwritten=False)
        self.assertEqual(self.asked, ["Acme", "Bolt", "Cog"])
        self.assertFalse(self.path.exists())

    def test_a_line_that_a_stop_cut_off_spoils_no_other(self) -> None:
        self.rate("Acme", "Bolt")
        whole = self.path.read_bytes()
        self.path.write_bytes(whole[:-30])
        self.rate("Acme", "Bolt", "Cog")
        self.rate("Acme", "Bolt", "Cog")
        self.assertEqual(self.asked, ["Acme", "Bolt", "Bolt", "Cog"])

    def test_a_file_of_anything_else_is_no_rating(self) -> None:
        self.path.parent.mkdir()
        for text in ("null", "[]", "[" * 100_000, '{"question": 1}', '{"question": "x", "verdict": []}', "\x00\x00"):
            with self.subTest(text[:40]):
                self.path.write_text(text, encoding="utf-8")
                self.assertEqual(self.rate("Acme").again, 0)
                self.path.unlink()

    def test_a_full_disk_costs_the_run_nothing(self) -> None:
        with mock.patch.object(files, "add_private", side_effect=FULL), self.assertLogs(review.log, "WARNING") as said:
            self.rate("Acme")
        self.assertIn("could not be kept in case this run is stopped: No space left on device", said.output[0])

    def test_ctrl_c_never_says_that_ratings_are_kept_which_could_not_be(self) -> None:
        kept, done = review.Kept(self.path), [listing(co="Acme") | {"verdict": dict(VERDICT)}]
        for unsaved, says in ((0, "1 finished review is kept"), (1, "Not every finished review could be saved")):
            kept.unsaved, shown = unsaved, io.StringIO()
            with (
                contextlib.redirect_stderr(shown),
                contextlib.redirect_stdout(shown),
                self.assertRaises(KeyboardInterrupt),
                run.reviews_counted_if_stopped(done, kept),
            ):
                raise KeyboardInterrupt
            self.assertIn(says, shown.getvalue())

    def test_a_review_that_failed_is_not_kept(self) -> None:
        with mock.patch.object(llm, "verdict", side_effect=llm.ClaudeError("no", fault=ai.Fault.SLOW)):
            found = review.review([listing(co="Acme")], self.cfg, kept=review.Kept(self.path))
        self.assertEqual(found[0]["verdict"]["decision"], "error")
        self.assertFalse(self.path.exists())

    def test_a_preview_finds_and_keeps_nothing(self) -> None:
        kept = review.Kept(None)
        review.review([listing(co="Acme")], self.cfg, kept=kept)
        kept.end(unwritten=True)
        self.assertFalse(self.path.parent.exists())

    @unittest.skipIf(sys.platform == "win32", "Windows has no such rights")
    def test_only_you_can_read_it(self) -> None:
        self.rate("Acme")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)


class SomebodyTypingAtThatMoment(unittest.TestCase):
    """You save a note after rolecrawl has read it and before it writes: both are in the note afterwards."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = CFG | {"roles_dir": Path(tmp.name) / "Roles", "tracker_dir": Path(tmp.name)}
        self.home = self.cfg["roles_dir"] / "Acme, Engineer - UK"
        self.home.mkdir(parents=True)
        self.index, self.application = self.home / "Index.md", self.home / "Application.md"

    def typed(self, note: Path, times: int = 1) -> Any:
        """You add a line to `note` while its saved copy is written, which is the last step before the note itself."""
        write, left = files.write_private, [None] * times

        def while_saving(path: Path, text: str) -> None:
            write(path, text)
            if left:
                left.pop()
                with note.open("a", encoding="utf-8") as f:
                    f.write(MINE)

        return mock.patch.object(files, "write_private", side_effect=while_saving)

    def test_every_change_to_a_note_keeps_what_you_typed_meanwhile(self) -> None:
        changes: dict[str, tuple[Path, Callable[[], object], str]] = {
            "a line in the Log": (
                self.application,
                lambda: draft.log(self.cfg, self.home, "drafting started"),
                "drafting started",
            ),
            "a draft that is done": (
                self.application,
                lambda: draft.record(self.cfg, self.home, draft.Outcome()),
                "drafted the CV",
            ),
            "a card back from a draft": (
                self.application,
                lambda: undo._log(self.cfg, self.home, "went to the bin"),
                "went to the bin",
            ),
            "a stub that is spent": (
                self.application,
                lambda: spent._log(self.cfg, self.home, "went to the bin"),
                "went to the bin",
            ),
            "a status": (
                self.index,
                lambda: draft.set_status(self.index, "To draft", only_from="Shortlisted"),
                'status: "To draft"',
            ),
            "a property": (
                self.index,
                lambda: liveness.change_field(self.index, "listing", "Closed"),
                'listing: "Closed"',
            ),
        }
        for what, (note, change, theirs) in changes.items():
            with self.subTest(what):
                files.write_text(self.index, INDEX)
                files.write_text(self.application, roles.application_note(self.cfg, self.home.name))
                with self.typed(note):
                    change()
                text = note.read_text(encoding="utf-8")
                self.assertIn(MINE.strip(), text)
                self.assertIn(theirs, text)
                self.assertEqual(text.count(theirs), 1)

    def test_a_card_that_you_moved_at_that_moment_stays_where_you_put_it(self) -> None:
        files.write_text(self.index, INDEX)
        write = files.write_private

        def moved(path: Path, text: str) -> None:
            write(path, text)
            files.write_text(self.index, INDEX.replace("Shortlisted", "Rejected"))

        with mock.patch.object(files, "write_private", side_effect=moved):
            self.assertFalse(draft.set_status(self.index, "To draft", only_from="Shortlisted"))
        self.assertIn("status: Rejected", self.index.read_text(encoding="utf-8"))

    def test_what_is_known_of_a_card_never_says_a_status_that_was_not_written(self) -> None:
        # Else a card that you moved back as its draft ended would look like one moved back after it: the draft would go.
        cards.told(self.home.name, "Drafting", INDEX.replace("Shortlisted", "Drafting"))
        known, write = cards.known(self.home.name), files.write_private
        changes: dict[str, tuple[str, int]] = {"moved": ("Shortlisted", 1), "changed at every try": ("Drafting", 99)}
        for what, (status, times) in changes.items():
            left = [None] * times
            files.write_text(self.index, INDEX.replace("Shortlisted", "Drafting"))

            def saved(path: Path, text: str, status: str = status, left: list[None] = left) -> None:
                write(path, text)
                if left:
                    left.pop()
                    files.write_text(self.index, INDEX.replace("Shortlisted", status) + MINE * len(left))

            with self.subTest(what), mock.patch.object(files, "write_private", side_effect=saved):
                with contextlib.suppress(common.NoteChangedError):
                    self.assertFalse(draft.set_status(self.index, "Ready to apply", only_from="Drafting"))
                self.assertEqual(cards.known(self.home.name), known)

    def test_init_leaves_a_note_that_you_save_while_it_changes_it(self) -> None:
        files.write_text(self.index, INDEX)
        long_ago = time.time() - 3600
        os.utime(self.index, (long_ago, long_ago))
        with self.typed(self.index):
            done = headings.rewrite(
                self.cfg, self.index, self.home.parent.parent / "backup", [lambda *a: a[2] + "New.\n"]
            )
        self.assertFalse(done)
        self.assertEqual(self.index.read_text(encoding="utf-8"), INDEX + MINE)

    def test_links_in_a_note_that_you_save_meanwhile_are_changed_in_what_you_saved(self) -> None:
        files.write_text(self.index, INDEX + "[[Old]]\n")
        with self.typed(self.index):
            self.assertTrue(restructure.relinked(self.index, lambda text: text.replace("[[Old]]", "[[New]]")))
        self.assertEqual(self.index.read_text(encoding="utf-8"), INDEX + "[[New]]\n" + MINE)

    def test_a_note_that_changes_every_time_is_left_alone_with_an_error(self) -> None:
        files.write_text(self.index, INDEX)
        with self.typed(self.index, times=99), self.assertRaises(common.NoteChangedError):
            liveness.change_field(self.index, "listing", "Closed")
        text = self.index.read_text(encoding="utf-8")
        self.assertEqual(text, INDEX + MINE * common.CHANGE_TRIES)
        self.assertEqual(unfinished_notes._saved_texts(), [])

    def test_a_note_that_has_gone_is_not_made_again(self) -> None:
        with self.assertRaises(FileNotFoundError):
            draft.set_status(self.index, "To draft", only_from="Shortlisted")
        self.assertFalse(self.index.exists())


class ARoleThatMovesWhileTheBoardIsRead(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = CFG | {"roles_dir": Path(tmp.name) / "Roles", "tracker_dir": Path(tmp.name)}
        for name in ("Acme", "Bolt", "Cog"):
            (self.cfg["roles_dir"] / name).mkdir(parents=True)
            files.write_text(self.cfg["roles_dir"] / name / "Index.md", INDEX.replace("/1", f"/{name}"))
        waits = mock.patch("rolecrawl.roles.time.sleep")
        self.sleep = waits.start()
        self.addCleanup(waits.stop)

    def read(self, at: str, then: Callable[[], object], **more: Any) -> list[str]:
        """The adverts on the board, when `then` happens just before the note of the role `at` is read."""
        read, left = files.read_note, [then]

        def reading(path: Path) -> str:
            if path.parent.name == at and left:
                left.pop()()
            return read(path)

        with mock.patch.object(files, "read_note", side_effect=reading):
            return [r.get("advert").rpartition("/")[2] for r in publish.tracked_roles(self.cfg, **more)]

    def test_a_role_that_you_rename_at_that_moment_is_read_under_its_new_name(self) -> None:
        home = self.cfg["roles_dir"]
        self.assertEqual(self.read("Bolt", lambda: (home / "Bolt").rename(home / "Zinc")), ["Acme", "Cog", "Bolt"])

    def test_a_role_that_you_delete_at_that_moment_is_no_error(self) -> None:
        note = self.cfg["roles_dir"] / "Bolt" / "Index.md"
        self.assertEqual(self.read("Bolt", note.unlink), ["Acme", "Cog"])

    def test_a_note_that_a_sync_tool_writes_again_is_waited_for(self) -> None:
        note = self.cfg["roles_dir"] / "Bolt" / "Index.md"
        text = note.read_text(encoding="utf-8")
        for at in range(1, roles.LOOKS):
            with self.subTest(at=at):
                waits = [lambda _: None] * (at - 1) + [lambda _: files.write_text(note, text)]
                self.sleep.side_effect = lambda s, waits=waits: waits.pop(0)(s)
                self.assertEqual(self.read("Bolt", note.unlink), ["Acme", "Bolt", "Cog"])

    def test_a_vault_that_goes_away_meanwhile_is_no_short_board(self) -> None:
        home = self.cfg["roles_dir"]
        for on_error in (None, lambda *_: None):
            with self.subTest(on_error=on_error), mock.patch.object(cards, "any_known", return_value=True):
                with self.assertRaises(roles.VaultAwayError):
                    self.read("Bolt", lambda: home.rename(home.with_name("Away")), on_error=on_error)
                home.with_name("Away").rename(home)

    def test_a_role_renamed_before_its_note_is_changed_is_left_for_the_next_run(self) -> None:
        home, change = self.cfg["roles_dir"], common.change_note

        def renamed(path: Path, *args: Any, **more: Any) -> bool:
            if path.parent == home / "Bolt" and path.parent.exists():
                path.parent.rename(home / "Zinc")
            return change(path, *args, **more)

        with mock.patch.object(layout, "change_note", side_effect=renamed):
            self.assertEqual(layout.refresh_documents(self.cfg), 2)
        self.assertEqual(sorted(p.name for p in home.iterdir()), ["Acme", "Cog", "Zinc"])
        with roles.left_if_gone(self.cfg):
            liveness.change_field(home / "Bolt" / "Index.md", "listing", "Closed")

    @unittest.skipIf(sys.platform == "win32", "making a link there needs a right that few have")
    def test_a_link_to_nothing_is_an_error_in_the_end_and_never_a_wait_for_good(self) -> None:
        note = self.cfg["roles_dir"] / "Bolt" / "Index.md"
        note.unlink()
        note.symlink_to("nowhere.md")
        if note not in roles.index_notes(self.cfg):
            self.skipTest("this Python lists no link to nothing")
        with self.assertRaises(FileNotFoundError):
            list(publish.tracked_roles(self.cfg))
        skipped: list[str] = []
        found = publish.tracked_roles(self.cfg, on_error=lambda p, _: skipped.append(p.parent.name))
        self.assertEqual((len(list(found)), skipped), (2, ["Bolt"]))


class ASavedFileThatIsDamaged(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        patch = mock.patch.object(common, "saved", side_effect=lambda name: self.folder / name)
        patch.start()
        self.addCleanup(patch.stop)

    def test_it_is_named_with_what_to_do_and_what_its_loss_costs(self) -> None:
        for name, default, text, costs in (
            ("seen.json", [], "", "has the AI rate adverts again"),
            ("seen.json", [], "null", "has the AI rate adverts again"),
            ("fingerprints.json", {}, "[]", "are then noticed from the next run on"),
            ("usage.json", {}, '{"2026-12": ', "are then counted from 0"),
            ("feeds.json", {}, "\x00\x00", "rolecrawl makes a new one"),
            ("feeds.json", {}, "[" * 100_000, "rolecrawl makes a new one"),
        ):
            with self.subTest(name, text=text[:20]):
                (self.folder / name).write_text(text, encoding="utf-8")
                with self.assertRaises(common.DamagedError) as stop:
                    common.load_state(name, default)
                said = str(stop.exception)
                self.assertIn(f"{name} is damaged and cannot be read, so this stopped. Put back a copy of it", said)
                self.assertIn(costs, said)
                self.assertNotIn(str(self.folder), stop.exception.summary)  # it goes in an alert

    def test_a_whole_file_or_none_is_read_as_before(self) -> None:
        self.assertEqual(common.load_state("seen.json", ["none"]), ["none"])
        (self.folder / "seen.json").write_text('["a"]', encoding="utf-8")
        self.assertEqual(common.load_state("seen.json", []), ["a"])

    def test_the_text_is_on_the_disk_before_the_file_takes_its_name(self) -> None:
        # Without it, a computer that loses its power can keep the new name and not the text: an empty file.
        steps: list[str] = []
        with (
            mock.patch.object(files, "to_disk", side_effect=lambda f: steps.append(f"disk {Path(f.name).name}")),
            mock.patch.object(files, "replace", side_effect=lambda _, dst: steps.append(f"name {dst.name}")),
        ):
            common.save_state("seen.json", ["a"])
        self.assertEqual(steps, ["disk .seen.json.tmp", "name seen.json"])


class ALogOnAFullDisk(unittest.TestCase):
    def logged(self, error: OSError) -> str:
        """What reaches the screen when a line cannot be written to the log for this reason."""
        shown = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            to_file = log_lines.LogFile(Path(tmp) / "pipeline.log", encoding="utf-8")
            self.addCleanup(to_file.close)
            with mock.patch.object(to_file, "flush", side_effect=error), mock.patch.object(sys, "stderr", shown):
                to_file.handle(logging.LogRecord("x", logging.INFO, "x.py", 1, "a line", None, None))
            to_file.close()
        return shown.getvalue()

    def test_a_full_disk_shows_no_traceback_for_each_line(self) -> None:
        self.assertEqual(self.logged(FULL), "")

    def test_what_could_not_be_done_is_said_with_the_reason_in_a_line(self) -> None:
        for formatter in (log_lines.LOG_FORMAT, log_lines.TerminalFormatter()):
            for error, says in ((FULL, "The disk is full."), (ValueError("no"), "Traceback")):
                with self.subTest(type(formatter).__name__, error=error):
                    try:
                        raise error
                    except Exception:  # noqa: BLE001 - the two above
                        record = logging.LogRecord("x", logging.ERROR, "x.py", 1, "not told", None, sys.exc_info())
                    said = formatter.format(record)
                    self.assertIn("not told\n" + says, said)
                    self.assertEqual("Traceback" in said, says == "Traceback")

    def test_any_other_error_is_shown_as_python_shows_it(self) -> None:
        self.assertIn("Traceback", self.logged(OSError(errno.EIO, "broken")))


class ASignInThatOllamaIsAskedFor(unittest.TestCase):
    def test_what_to_do_is_said_for_every_ai(self) -> None:
        for name, row in ai.PROVIDERS.items():
            with self.subTest(name):
                self.assertTrue(ai.sign_in(row).strip())
