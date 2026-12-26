"""How things stand: what needs you, the last and next run, the watcher, the board and the AI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import (
    ai,
    ai_program,
    cards,
    cli,
    files,
    gate,
    llm,
    names,
    publish,
    relocate,
    saved_files,
    schedule,
    settings_file,
    status,
    systems,
    ui,
    unfinished_notes,
    work_marks,
)

from . import ASK_SYSTEM
from .support import (
    CFG,
    NOTHING_SET_UP,
    ai_allowed,
    in_the_container,
    only_in_cloud,
    own_state_folder,
    posix_only,
    wait_for,
)

NOW = datetime(2026, 12, 24, 16, 50)  # a Thursday
SIGNED_OUT = "Claude is signed out. Run `claude`, then /login."
WAITING = status.WAITS[names.WAITING]
AT_LIMIT = "Claude's usage limit is reached for now (resets at 18:00). Calls will work again when it resets."


class Fixture(unittest.TestCase):
    """A vault, a state folder and a clock of the test's own, with a timer that starts the runs and a watcher."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.vault, self.logs, self.units = (self.root / name for name in ("Notes", "logs", "units"))
        tracker = self.vault / "Job search"
        for folder in (tracker / "Roles", self.logs, self.units / "timers.target.wants"):
            folder.mkdir(parents=True)
        self.cfg = CFG | {"vault": self.vault, "tracker_dir": tracker, "roles_dir": tracker / "Roles"}
        self.cfg |= {"run_days": "daily", "run_times": ["07:00"], "max_calls_per_day": 400}
        self.state = own_state_folder(self)
        self.system = NOTHING_SET_UP
        self.now: datetime = NOW
        self.enterContext(mock.patch.object(status, "datetime", wraps=datetime)).now.side_effect = lambda: self.now
        for target, attribute, value in (
            (schedule, "LOGS", self.logs),
            (status, "LOGS", self.logs),
            (status, "STATE", self.state),
            (schedule, "USER_UNITS", self.units),
            (sys, "platform", "linux"),
            (schedule, "can_install", lambda: True),  # with systemd, whatever system the tests run on
        ):
            self.enterContext(mock.patch.object(target, attribute, value))
        self.enterContext(mock.patch("time.time", self.clock))
        self.config, self.evidence = self.root / "config.toml", self.root / "My evidence.md"
        files.write_text(self.evidence, "Nine years of building web services.\n")
        self.save_config()
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(self.config)}))
        self.write_timer()
        self.beat(NOW - timedelta(seconds=20))
        self.work = work_marks.start_work("watcher")
        self.addCleanup(self.stop_watcher)
        self.lines = {status.LAST_RUN: "2026-12-24 07:04, 4 roles added"}
        self.said: str | None = None  # what Status.md holds, when that is not self.lines

    def save_config(self, *more: str) -> None:
        """The tests' settings with these and the fixture's own, saved a week ago."""
        mine = {
            "vault": json.dumps(str(self.vault)),
            "tracker_folder": '"Job search"',
            "run_times": '["07:00"]',
            "evidence_file": json.dumps(str(self.evidence)),
        } | dict(line.split(" = ", 1) for line in more)
        shipped = (Path(__file__).parent / "config.toml").read_text(encoding="utf-8").splitlines()
        left_out = tuple(f"{name} = " for name in (*mine, "max_calls_per_day"))
        kept = [line for line in shipped if not line.startswith(left_out)]
        files.write_text(self.config, "\n".join([*(f"{k} = {v}" for k, v in mine.items()), *kept]) + "\n")
        self.dated(self.config, NOW - timedelta(days=7))

    def stop_watcher(self, last_look: datetime | None = None) -> None:
        """End the watcher, which last read the whole board then."""
        if self.work is not None:
            work_marks.end_work(self.work)
        self.work = None
        if last_look:
            self.beat(last_look)

    def clock(self) -> float:
        return self.now.timestamp()

    def write_timer(self) -> None:
        """The timer as `schedule` writes and enables it, a week ago."""
        timer = self.units / schedule.TIMER
        files.write_text(timer, schedule.timer_text(self.cfg))
        self.dated(timer, NOW - timedelta(days=7))
        link = self.units / "timers.target.wants" / schedule.TIMER
        link.unlink(missing_ok=True)
        link.symlink_to(timer)

    def dated(self, path: Path, at: datetime) -> None:
        os.utime(path, (at.timestamp(), at.timestamp()))

    def beat(self, at: datetime, runs: bool = False) -> None:
        files.write_text(self.logs / "watch.alive", f"{at.isoformat()}\nruns={'yes' if runs else 'no'}\n")
        self.dated(self.logs / "watch.alive", at)

    def card(self, name: str, at: str, ago: timedelta = timedelta(days=1)) -> Path:
        index = Path(self.cfg["roles_dir"], name, "Index.md")
        index.parent.mkdir()
        files.write_text(index, f'---\nstatus: "{at}"\n---\n')
        self.dated(index, NOW - ago)
        return index

    def standing(self, **kwargs: Any) -> status.Standing:
        return status.standing(self.cfg, status.Vault(self.cfg).read(dict(self.lines)), self.system, **kwargs)

    def problem(self) -> status.Problem:
        """The one thing that needs you."""
        found = self.standing().problems
        self.assertEqual(len(found), 1, found)
        return found[0]

    def screen(self, *args: str, columns: int = 80, terminal: bool = False) -> str:
        """What `status` prints, from cli.run to the last line, as you type it."""
        out = io.StringIO()
        if terminal:
            out.isatty = lambda: True  # type: ignore[method-assign]
        note = status.status_file(self.cfg)
        if note.parent.is_dir():
            files.write_text(note, self.said or "".join(f"- **{k}:** {v}\n" for k, v in self.lines.items()))
        with (
            mock.patch.object(status, "ask_system", return_value=self.system),
            mock.patch.dict(os.environ, {"COLUMNS": str(columns), "TERM": "dumb"}),
            contextlib.redirect_stdout(out),
            mock.patch("sys.argv", ["rolecrawl", "status", *args]),
        ):
            cli.run("status", "status", "main", list(args))
        return out.getvalue()

    def fields(self) -> dict[str, Any]:
        """What `status --json` prints."""
        found: dict[str, Any] = json.loads(self.screen("--json"))
        return found


class WhatNeedsYou(Fixture):
    """A problem is listed only when there is something for you to do about it."""

    def test_with_all_well_nothing_needs_you(self) -> None:
        self.assertEqual(self.standing().problems, [])
        self.assertTrue(self.screen().startswith("Nothing needs you.\n"))

    def test_a_run_that_stopped_says_when_and_why_and_what_to_do(self) -> None:
        self.lines[status.LAST_ATTEMPT] = f"2026-12-24 07:01, stopped: {SIGNED_OUT} Nothing was changed."
        p = self.problem()
        self.assertEqual(p.what, "The run today at 07:01 stopped. Claude is signed out.")
        self.assertEqual(p.fix, "Run `claude`, then /login.")

    def test_a_run_that_stopped_with_no_advice_names_the_log(self) -> None:
        self.lines[status.LAST_ATTEMPT] = "2026-12-24 07:01, stopped: something odd went wrong"
        self.assertIn("pipeline.log", self.problem().fix)
        self.assertIn("rolecrawl run", self.problem().fix)

    def test_a_run_that_stopped_partway_is_said_in_one_sentence(self) -> None:
        self.lines[status.LAST_ATTEMPT] = "2026-12-24 07:01, stopped partway: 3 of 9 adverts were reviewed. Do x."
        self.assertEqual(self.problem().what, "The run today at 07:01 stopped partway: 3 of 9 adverts were reviewed.")

    def test_a_limit_that_ends_by_itself_needs_nobody(self) -> None:
        for why in (AT_LIMIT, str(llm.CallLimitError(400))):
            with self.subTest(why):
                self.lines[status.LAST_ATTEMPT] = f"2026-12-24 07:01, stopped: {why}"
                self.lines[WAITING] = f"since 2026-12-24 16:40, {why}"
                self.assertEqual(self.standing().problems, [])
        self.assertIn("stopped today at 07:01: today's limit of 400 calls", self.screen())

    def test_the_words_of_a_limit_that_ends_by_itself_are_those_llm_uses(self) -> None:
        ends = {fault for fault, words in llm.WORDS.items() if status.goes_away(words)}
        self.assertEqual(ends, {llm.Fault.LIMIT, llm.Fault.BUSY, llm.Fault.TOO_MANY})

    def test_waiting_cards_are_counted_with_when_the_reason_was_seen(self) -> None:
        self.card("Brightwell, Engineer", names.TO_DRAFT)
        self.card("Kelp, Engineer", names.TO_DRAFT)
        self.lines[WAITING] = f"since 2026-12-24 16:40, {SIGNED_OUT}"
        self.assertEqual(self.problem().what, "2 cards wait: Claude is signed out (seen today at 16:40).")
        self.assertEqual(self.problem().fix, "Run `claude`, then /login.")

    def test_when_drafting_alone_waits_only_its_cards_are_counted(self) -> None:
        self.card("Brightwell, Engineer", names.TO_DRAFT)
        files.write_text(self.cfg["roles_dir"] / "Nook.md", '---\nstatus: "To add"\n---\n')
        for what, says in (
            (names.DRAFT_WAITING, "1 card waits: "),
            (names.ADD_WAITING, "1 card waits: "),
            (names.WAITING, "2 cards wait: "),
        ):
            with self.subTest(what):
                status.write_watcher_status(self.cfg, "2026-12-24 16:40", [], SIGNED_OUT, what)
                said = status.status_lines(status.status_file(self.cfg))
                self.assertEqual(status.waits(said), (status.WAITS[what], SIGNED_OUT))
                self.lines = {
                    status.LAST_RUN: self.lines[status.LAST_RUN],
                    status.WAITS[what]: said[status.WAITS[what]],
                }
                self.assertTrue(self.problem().what.startswith(says), self.problem().what)

    def test_an_evidence_file_that_no_run_can_use_is_said_before_the_run(self) -> None:
        evidence = self.root / "Evidence.md"
        self.cfg["evidence_file"] = evidence
        self.save_config(f"evidence_file = {json.dumps(str(evidence))}")
        self.assertIn("there's no file there", " ".join(self.screen().split()))
        evidence.write_bytes(b"caf\xe9")
        self.assertIn("is saved in another encoding", " ".join(self.screen().split()))
        files.write_text(evidence, files.find("templates/Evidence.md").read_text(encoding="utf-8"))
        said = " ".join(self.screen().split())
        self.assertIn("of the template's placeholders in square brackets", said)
        self.assertIn("rolecrawl init --from <your CV>", said)
        self.assertNotIn("Nothing was changed", said)

    def test_one_repair_for_a_run_and_the_drafts_is_named_once(self) -> None:
        self.lines[WAITING] = f"since 2026-12-24 16:40, {SIGNED_OUT}"
        self.lines[status.LAST_ATTEMPT] = f"2026-12-24 07:01, stopped: Stopped before any role was added: {SIGNED_OUT}"
        self.assertEqual(self.problem().label, WAITING)

    def test_drafts_and_adverts_that_failed_are_named(self) -> None:
        for name in ("Brightwell", "Jura", "Kelp", "Loom"):
            self.card(name, names.DRAFT_FAILED)
        files.write_text(self.cfg["roles_dir"] / "Nook.md", '---\nstatus: "Add failed"\n---\n')
        drafts, adverts = self.standing().problems
        self.assertEqual(drafts.what, "4 drafts failed: Brightwell; Jura; Kelp and 1 more.")
        self.assertEqual(adverts.what, "1 advert could not be added: Nook.")

    def test_a_slip_in_a_status_is_named_and_a_status_of_your_own_is_only_counted(self) -> None:
        self.card("Brightwell", "Aplied")
        self.card("Kelp", "On hold")
        self.assertEqual(
            self.problem().what, 'Brightwell is on no column: its status is "Aplied". Did you mean Applied?'
        )
        self.assertIn("1 On hold", self.screen())

    def test_a_slip_on_a_card_you_add_is_named_too(self) -> None:
        note = self.cfg["roles_dir"] / "Kelp.md"
        note.write_text("---\nstatus: To ad\nadvert: https://jobs.example.com/kelp/1\n---\n", encoding="utf-8")
        self.dated(note, NOW - timedelta(hours=1))
        self.assertEqual(self.problem().what, 'Kelp.md is on no column: its status is "To ad". Did you mean To add?')

    def test_a_status_you_are_typing_is_no_slip_yet(self) -> None:
        self.card("Brightwell", "Appl", ago=timedelta(seconds=10))
        self.assertEqual(self.standing().problems, [])

    def test_a_full_disk_is_named_before_all_else(self) -> None:
        self.lines[status.LAST_ATTEMPT] = f"2026-12-24 07:01, stopped: {files.DISK_FULL}"
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(total=9, free=3_000_000)):
            first, *others = self.standing().problems
        self.assertEqual(first.what, "The disk with the adverts that a run saves has 3 MB left, and it needs 400 MB.")
        self.assertNotIn(status.DISK, [p.label for p in others])  # one disk, one repair

    def test_each_disk_is_asked_for_what_it_needs(self) -> None:
        for full, free, named in (
            (self.vault, 40_000_000, "your vault"),
            (self.vault, 60_000_000, ""),
            (self.state, 40_000_000, "rolecrawl's own files"),
            (None, 0, ""),
        ):

            def usage(folder: Path, full: Path | None = full, free: int = free) -> mock.Mock:
                left = free if folder == full else 10**12
                return mock.Mock(total=0 if full is None else 10**12, free=0 if full is None else left)

            with self.subTest(named=named, free=free), mock.patch("shutil.disk_usage", side_effect=usage):
                said = self.screen()
                self.assertEqual("The disk with" in said, bool(named))
                self.assertIn(named, said)

    def test_before_the_first_run_the_disk_where_its_folder_will_be_is_asked(self) -> None:
        self.assertEqual(status.made(self.root / "cache" / "rolecrawl"), self.root)
        self.assertEqual(status.made(self.vault), self.vault)

    def test_a_vault_that_is_gone_is_said_and_what_it_held_is_not_known(self) -> None:
        self.vault.rename(self.root / "Elsewhere")
        said = self.screen()
        self.assertTrue(said.startswith("1 thing needs you\n  ! Your vault is not at "), said)
        self.assertRegex(said, r"Last run +not known")
        self.assertRegex(said, r"Cards +not known")
        self.assertEqual([self.fields()[name] for name in ("ok", "last_run", "board")], [False, None, None])

    def test_an_empty_place_where_the_vaults_drive_goes_is_no_empty_board(self) -> None:
        self.assertTrue(self.screen().startswith("Nothing needs you.\n"))
        with mock.patch.object(cards, "any_known", return_value=True):
            (self.vault / "Job search").rename(self.root / "Elsewhere")
            said = self.screen()
        self.assertRegex(said, r"The folder of your roles, .* is not there")
        self.assertRegex(said, r"Cards +not known")

    @posix_only("needs a folder that this user cannot open")
    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "needs a user who is not root")
    def test_a_vault_that_cannot_be_opened_is_said(self) -> None:
        self.cfg["roles_dir"].chmod(0)
        self.addCleanup(self.cfg["roles_dir"].chmod, 0o700)
        self.assertIn("cannot be read (Permission denied), so no run starts", self.screen())

    def test_a_vault_that_hangs_leaves_the_rest_to_be_said(self) -> None:
        go, real = threading.Event(), status.board
        self.addCleanup(go.set)

        def hangs(cfg: dict[str, Any]) -> status.Board:
            wait_for(go)
            return real(cfg)

        with (
            mock.patch.object(status, "ANSWER_WITHIN", 0.2),
            mock.patch.object(status, "board", side_effect=hangs),
        ):
            said = self.screen()
        self.assertIn("did not answer within", said)
        self.assertRegex(said, r"Last run +today at 07:04")  # read before it hung
        self.assertRegex(said, r"Next run +tomorrow at 07:00")
        self.assertRegex(said, r"Cards +not known")

    def test_a_status_note_that_cannot_be_read_is_no_note_without_a_run(self) -> None:
        note = status.status_file(self.cfg)
        self.lines[status.LAST_RUN] = "2026-12-20 07:04, 4 roles added"
        self.assertIn("No run has ended since", self.screen())
        for how in ("cloud", "bytes"):
            with (
                self.subTest(how),
                only_in_cloud({note}) if how == "cloud" else contextlib.nullcontext(),
                mock.patch.object(
                    files,
                    "note_text",
                    side_effect=files.InCloud("only in the cloud") if how == "cloud" else files.NotTextError(note),
                ),
            ):
                said = self.screen()
                self.assertTrue(said.startswith("Nothing needs you."), said)
                self.assertRegex(said, r"Last run +not known, as Status.md could not be read")
                self.assertIsNone(self.fields()["last_run"])

    def test_a_run_that_goes_on_for_too_long_is_said_with_its_process(self) -> None:
        work = work_marks.start_work("run")
        assert work is not None
        self.addCleanup(work_marks.end_work, work)
        self.dated(work_marks._work_file("run"), NOW - timedelta(hours=3))
        p = self.problem()
        self.assertEqual(p.what, "The run that began today at 13:50 is still going, so no other run can start.")
        self.assertIn(f"end process {os.getpid()},", p.fix)
        self.assertEqual(list(self.state.rglob("*.told")), [])  # `status` writes nothing

    def test_a_stop_for_another_run_needs_nobody(self) -> None:
        for why in (
            f"{work_marks.ALREADY_GOING}, so this one stopped.",
            f"A run started at 2026-12-24 01:00 {work_marks.STILL_GOING}.",
        ):
            with self.subTest(why):
                self.lines[status.LAST_ATTEMPT] = f"2026-12-24 07:00, stopped: {why}"
                self.assertEqual(self.standing().problems, [])

    def test_a_reason_to_wait_counts_no_longer_once_a_run_has_worked_or_the_watcher_is_off(self) -> None:
        self.lines[WAITING] = f"since 2026-12-24 06:40, {SIGNED_OUT}"
        self.assertEqual(self.standing().problems, [])  # the run of 07:04 worked with the AI
        self.lines[WAITING] = f"since 2026-12-24 16:40, {SIGNED_OUT}"
        self.assertEqual(self.problem().label, WAITING)
        self.stop_watcher(NOW - timedelta(hours=3))
        self.assertEqual(self.standing().problems, [])

    def test_a_time_from_a_wrong_clock_is_passed_over(self) -> None:
        self.lines[status.LAST_RUN] = "2027-06-24 07:04, 4 roles added"
        self.assertIn("No run has ended since", self.problem().what)
        self.assertRegex(self.screen(), r"Last run +none has finished yet")

    def test_notes_only_in_the_cloud_are_counted_and_left_there(self) -> None:
        index = self.card("Brightwell", names.TO_DRAFT)
        with only_in_cloud({index}):
            s = self.standing()
        self.assertEqual([p.label for p in s.problems], ["Only in the cloud"])
        assert s.board
        self.assertEqual(s.board.counts, {})


class TheWatcher(Fixture):
    """Whether something watches the board."""

    def test_a_watcher_at_work_says_when_it_last_looked(self) -> None:
        self.assertEqual(self.standing().watching.words, "looked at the board 20 seconds ago")

    def test_one_that_stopped_is_a_problem_when_it_is_set_up(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        self.system = status.System(watcher=True, cron=[])
        self.assertIn("The watcher has stopped", self.problem().what)
        self.assertIn("today at 13:50", self.problem().what)
        self.assertEqual(self.standing().watching.state, "stopped")

    def test_the_step_that_starts_it_fits_this_computer(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        self.card("Brightwell", names.TO_DRAFT)
        for image, systemd, says in (
            (True, True, "docker compose up -d"),
            (False, False, "watch running"),
            (False, True, "rolecrawl schedule"),
        ):
            with (
                self.subTest(says),
                mock.patch.object(systems, "in_image", return_value=image),
                mock.patch.object(schedule, "can_install", return_value=systemd),
            ):
                self.assertIn(says, self.problem().fix)

    def test_one_in_a_new_container_was_never_started_so_it_has_not_stopped(self) -> None:
        self.stop_watcher()
        (self.logs / "watch.alive").unlink()
        self.lines.pop(status.WATCHER, None)
        self.system = status.System(watcher=True, cron=[])
        with in_the_container():
            found = self.standing().watching
        assert found.problem
        self.assertEqual(found.words, "not started yet")
        self.assertIn("has not been started yet", found.problem.what)
        self.assertIn("docker compose up -d", found.problem.fix)

    def test_what_the_system_does_not_answer_is_not_known(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()
        self.system = status.System(watcher=None, cron=[])
        said = self.screen()
        self.assertTrue(said.startswith("Nothing needs you.\n"), said)
        self.assertRegex(said, r"Watcher +not known, as the system did not answer")
        self.assertRegex(said, r"Next run +not known")
        self.assertIsNone(self.fields()["watcher"])

    def test_a_lock_that_cannot_be_opened_is_no_stopped_watcher(self) -> None:
        self.system = status.System(watcher=True, cron=[])
        with mock.patch.object(work_marks, "work_on", side_effect=PermissionError):
            self.assertEqual(self.standing().watching.state, "running")  # it wrote a moment ago
            self.beat(NOW - timedelta(hours=3))
            s = self.standing()
        self.assertEqual((s.watching.state, s.problems), (status.UNKNOWN, []))

    def test_none_is_no_problem_until_a_card_waits_for_it(self) -> None:
        self.stop_watcher(NOW - timedelta(hours=3))
        s = self.standing()
        self.assertEqual((s.watching.state, s.problems), ("not set up", []))
        self.card("Brightwell", names.TO_DRAFT)
        self.assertEqual(self.problem().what, "1 card waits, and nothing watches the board.")

    def test_one_that_does_not_read_the_whole_board_is_said_with_its_log_and_the_restart(self) -> None:
        for began, problems in ((NOW, 0), (NOW - timedelta(hours=1), 1)):
            self.dated(work_marks._work_file("watcher"), began)
            self.beat(NOW - timedelta(hours=1))
            with self.subTest(began=began):
                s = self.standing()
                self.assertEqual((s.watching.state, len(s.problems)), ("running", problems))
        p = self.problem()
        self.assertEqual(p.what, "The watcher is running, but has not read every card since today at 15:50.")
        self.assertIn("watch.log", p.fix)
        self.assertIn("schedule starts it again", p.fix)

    def test_one_on_another_computer_counts_by_what_the_note_says(self) -> None:
        self.stop_watcher()
        (self.logs / "watch.alive").unlink()
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()
        self.lines |= {
            status.WATCHER: "last checked the board at 2026-12-24 16:45",
            status.NEXT_RUN: "2026-12-25 07:00",
        }
        self.card("Brightwell", names.TO_DRAFT)
        s = self.standing()
        self.assertEqual((s.problems, s.watching.state), ([], "running"))
        self.assertIn("tomorrow at 07:00, on another computer", self.screen())
        self.now = NOW + timedelta(hours=1)  # and once it has said nothing for long, that is said
        self.assertEqual(self.standing().watching.state, "stopped")
        p = self.problem()
        self.assertEqual(
            p.what,
            "The watcher on another computer last looked at the board today at 16:45, so nothing acts on the cards you move.",
        )
        self.assertNotIn("schedule", self.screen())  # which would start a second one

    def test_the_watcher_of_this_computer_is_never_called_another_ones(self) -> None:
        status.write_watcher_status(self.cfg, "2026-12-24 16:40", [])
        self.lines = status.status_lines(status.status_file(self.cfg))
        self.stop_watcher(NOW - timedelta(minutes=20))  # its last look was before it wrote
        self.assertEqual(self.standing().watching.state, "not set up")
        self.lines[status.WATCHER] = "last checked the board at 2026-12-24 16:45"  # as another one wrote it since
        self.assertTrue(self.standing().watching.elsewhere)


class TheNextRun(Fixture):
    """When the next run starts, by what starts the runs here."""

    def off(self) -> None:
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()

    def test_a_timer_gives_its_next_time(self) -> None:
        self.assertEqual(self.standing().plan.at, datetime(2026, 12, 25, 7))

    def test_a_timer_with_older_times_gives_those_and_says_what_to_run(self) -> None:
        self.cfg["run_times"] = ["09:00"]
        self.assertEqual(self.standing().plan.at, datetime(2026, 12, 25, 7))
        self.assertIn("The runs keep their old times", self.problem().what)
        self.assertIn("rolecrawl schedule", self.problem().fix)

    def test_the_days_of_a_timer_are_read_too(self) -> None:
        self.cfg["run_days"] = ["Mon", "Wed"]
        self.write_timer()
        self.assertEqual(self.standing().plan.at, datetime(2026, 12, 28, 7))

    def test_with_the_schedule_off_no_run_is_planned_and_it_says_how_to_plan_one(self) -> None:
        self.off()
        s = self.standing()
        self.assertEqual((s.plan.at, s.problems), (None, []))
        said = self.screen()
        self.assertTrue(said.startswith("Nothing needs you. No run is planned.\n"), said)
        self.assertIn("rolecrawl schedule sets them up", said)

    def test_a_timer_switched_off_by_itself_is_said(self) -> None:
        (self.units / "timers.target.wants" / schedule.TIMER).unlink()
        self.system = status.System(watcher=True, cron=[])
        self.assertIsNone(self.standing().plan.at)
        self.assertEqual(self.problem().what, "The timer that starts the runs is switched off, so no run starts.")
        self.assertIn("rolecrawl schedule switches it on again.", self.problem().fix)

    def test_a_watcher_that_starts_the_runs_gives_the_next_one(self) -> None:
        self.off()
        self.beat(NOW, runs=True)
        self.assertEqual(self.standing().plan.at, datetime(2026, 12, 25, 7))

    def test_a_watcher_that_has_just_started_says_itself_that_it_starts_the_runs(self) -> None:
        self.off()
        (self.logs / "watch.alive").unlink()
        status.write_watcher_status(self.cfg, "2026-12-24 16:50", [], runs=True)
        text = status.status_file(self.cfg).read_text(encoding="utf-8")
        self.assertIn("- **Next run:** 2026-12-25 07:00\n", text)

    def test_a_run_that_the_watcher_did_not_make_is_said_on_the_next_day_too(self) -> None:
        self.off()
        self.beat(NOW, runs=True)
        self.save_config('tracker_folder = "Job search"', 'run_times = ["23:30"]')
        self.cfg["run_times"] = ["23:30"]
        self.lines[status.LAST_RUN] = "2026-12-22 23:34, 4 roles added"
        self.assertEqual(self.standing().problems, [])  # nothing says since when it has these times
        plan = {"run_days": "daily", "run_times": ["23:30"], "since": "2026-12-20 10:00"}
        saved_files.save_state("watch.json", {"plan": plan})
        said = self.screen()
        self.assertIn("since the one that was due yesterday at 23:30", said)
        self.assertIn("on the same day alone", said)
        saved_files.save_state("watch.json", {"plan": plan | {"since": "2026-12-24 10:00"}})
        self.assertEqual(self.standing().problems, [])  # these times are newer than that

    def test_cron_gives_a_time_only_when_its_lines_are_those_of_the_settings(self) -> None:
        self.off()
        line = schedule.cron_line(self.cfg, "/usr/bin/python3")
        self.system = status.System(watcher=False, cron=line)
        self.assertEqual(self.standing().plan[:2], (datetime(2026, 12, 25, 7), "by cron"))
        self.system = status.System(watcher=False, cron=["5 4 * * * rolecrawl run"])
        self.assertEqual(self.standing().plan[:2], (None, "at the times in your crontab"))
        self.system = status.System(watcher=False, cron=None)
        self.assertRegex(self.screen(), r"Next run +not known, as crontab did not answer")

    def test_a_run_that_cron_did_not_make_is_said(self) -> None:
        self.off()
        self.system = status.System(watcher=False, cron=schedule.cron_line(self.cfg, "/usr/bin/python3"))
        self.lines[status.LAST_RUN] = "2026-12-23 07:04, 4 roles added"
        p = self.problem()
        self.assertEqual(p.what, "No run has ended since the one that was due today at 07:00.")
        self.assertIn("cron makes up for none.", p.fix)
        self.dated(self.config, NOW - timedelta(hours=2))  # set up since
        self.assertEqual(self.standing().problems, [])

    def test_a_run_that_was_due_and_never_ended_is_said(self) -> None:
        self.lines[status.LAST_RUN] = "2026-12-23 07:04, 4 roles added"
        self.assertEqual(self.problem().what, "No run has ended since the one that was due today at 07:00.")

    def test_no_run_counts_as_missed_too_soon(self) -> None:
        self.lines[status.LAST_RUN] = "2026-12-23 07:04, 4 roles added"
        self.now = datetime(2026, 12, 24, 7, 50)  # it can start late, and takes a while
        self.assertEqual(self.standing().problems, [])
        self.now: datetime = NOW
        self.dated(self.units / schedule.TIMER, NOW - timedelta(hours=2))  # scheduled since
        self.assertEqual(self.standing().problems, [])

    def test_a_run_going_on_is_said_and_is_not_missed(self) -> None:
        self.lines[status.LAST_RUN] = "2026-12-23 07:04, 4 roles added"
        work = work_marks.start_work("run")
        assert work is not None
        self.addCleanup(work_marks.end_work, work)
        self.dated(work_marks._work_file("run"), datetime(2026, 12, 24, 16, 40))
        self.assertIn("one is going on, since today at 16:40. The last to end was yesterday at 07:04", self.screen())


class WhatTheSystemSays(unittest.TestCase):
    """crontab and the like are asked once, before the shared files are locked."""

    def test_cron_is_asked_only_where_nothing_else_starts_the_runs(self) -> None:
        for timer, watcher_runs, asked in ((True, False, 0), (False, True, 0), (False, False, 1)):
            with (
                self.subTest(timer=timer, watcher_runs=watcher_runs),
                mock.patch.object(schedule, "watcher_is_scheduler", return_value=False),
                mock.patch.object(schedule, "timer_installed", return_value=timer),
                mock.patch.object(schedule, "watcher_runs", return_value=watcher_runs),
                mock.patch.object(schedule, "watcher_installed", return_value=True),
                mock.patch.object(schedule, "cron_runs", return_value=["a line"]) as cron,
            ):
                self.assertTrue(ASK_SYSTEM().watcher)
                self.assertEqual(cron.call_count, asked)

    def test_a_watcher_asks_nothing_that_it_knows_itself(self) -> None:
        for platform in ("win32", "darwin"):
            with (
                self.subTest(platform),
                mock.patch.object(sys, "platform", platform),
                mock.patch("subprocess.run") as started,
            ):
                self.assertEqual(ASK_SYSTEM(watched=True, runs=True), status.System(watcher=True, cron=[]))
                with mock.patch.object(schedule, "at_work", return_value=True):  # nor a run that it started
                    self.assertEqual(ASK_SYSTEM(), status.System(watcher=True, cron=[]))
                started.assert_not_called()

    def test_a_program_that_does_not_answer_is_no_answer(self) -> None:
        for platform, name in (("win32", "schtasks"), ("darwin", "launchctl"), ("linux", "crontab")):
            for how in (subprocess.TimeoutExpired(name, 5), OSError("no such program")):
                with (
                    self.subTest(platform=platform, how=type(how).__name__),
                    mock.patch.object(sys, "platform", platform),
                    mock.patch.object(schedule, "agent_file", return_value=Path(__file__)),
                    mock.patch.object(schedule, "domain", return_value="gui/501"),
                    mock.patch.object(files, "program_path", return_value=f"/bin/{name}"),
                    mock.patch("subprocess.run", side_effect=how) as started,
                ):
                    said = ASK_SYSTEM()
                    self.assertEqual(started.call_args.kwargs["timeout"], schedule.ASK_WITHIN)
                    if platform == "linux":
                        self.assertEqual(said.cron, None if isinstance(how, subprocess.TimeoutExpired) else [])
                    else:
                        self.assertIsNone(said.watcher)


class TheNote(Fixture):
    """Status.md opens with what needs you, and its lines are what a run, the watcher and `status` leave each other."""

    def written(self) -> str:
        return status.status_file(self.cfg).read_text(encoding="utf-8")

    def test_with_nothing_wrong_it_says_so_first(self) -> None:
        status.write_status(self.cfg, "2026-12-24 07:04", 4, failed=1)
        status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
        self.assertEqual(
            self.written().split("\n\n")[:2],
            [
                "Nothing needs you.",
                (
                    "- **Last run:** 2026-12-24 07:04, 4 roles added, 1 review failed\n"
                    "- **Next run:** 2026-12-25 07:00\n"
                    "- **Watcher:** last checked the board at 2026-12-24 16:50\n"
                    "- **AI:** Claude. 0 of 400 calls used today"
                ),
            ],
        )

    def test_what_needs_you_comes_first_and_is_not_said_twice(self) -> None:
        self.card("Brightwell", names.DRAFT_FAILED)
        status.write_status(self.cfg, "2026-12-24 07:04", problem=SIGNED_OUT)
        text = self.written()
        self.assertTrue(text.startswith("**Needs you:** 2 things.\n\n- **Last attempt:** 2026-12-24 07:04, stopped: "))
        self.assertIn("- **Draft failed:** 1 draft failed: Brightwell.", text)
        self.assertEqual(text.count("signed out"), 1)

    def test_a_run_clears_what_the_watcher_said_of_settings_that_are_right_now(self) -> None:
        wrong = "Your last change is not in use. Put salary right."
        status.write_watcher_status(self.cfg, "2026-12-24 16:40", [], settings_wrong=wrong)
        self.assertIn("Put salary right", self.written())
        with mock.patch.object(settings_file, "read_config", side_effect=SystemExit("still wrong")):
            status.write_status(self.cfg, "2026-12-24 16:45", 4)
            self.assertIn("Put salary right", self.written())
        status.write_status(self.cfg, "2026-12-24 16:50", 4)
        self.assertNotIn("Put salary right", self.written())

    def test_a_reason_to_wait_keeps_the_time_it_was_first_seen(self) -> None:
        for minute in (40, 50):
            status.write_watcher_status(self.cfg, f"2026-12-24 16:{minute}", [], SIGNED_OUT)
        self.assertIn(f"- **{WAITING}:** since 2026-12-24 16:40, Claude is signed out.", self.written())
        status.write_watcher_status(self.cfg, "2026-12-24 16:55", [], SIGNED_OUT, names.DRAFT_WAITING)
        self.assertIn("- **Drafting is waiting:** since 2026-12-24 16:55, Claude is signed out.", self.written())
        self.assertNotIn(WAITING, self.written())
        status.write_watcher_status(self.cfg, "2026-12-24 17:00", [])
        self.assertNotIn("waiting", self.written())

    def test_a_vault_that_is_away_is_never_written_to(self) -> None:
        self.vault.rename(self.root / "elsewhere")
        with self.assertLogs("rolecrawl.status", "WARNING") as said:
            status.write_status(self.cfg, "2026-12-24 07:04", 4)
        self.assertFalse(self.vault.exists())
        self.assertNotIn(str(self.vault), said.output[0])

    def test_what_the_note_says_is_read_back_as_it_was_said(self) -> None:
        for said in (
            SIGNED_OUT,
            "None of the 9 adverts has a title of yours. Add it to job_titles.",
            "[a](b) *c* %% 5 < 6",
        ):
            with self.subTest(said):
                status.write_status(self.cfg, "2026-12-24 07:04", problem=said)
                lines = status.status_lines(status.status_file(self.cfg))
                self.assertEqual(status.stopped_why(lines), said)
        self.assertIn(r"\[a\]\(b\)", self.written())

    def test_a_note_from_an_earlier_version_is_read(self) -> None:
        path = status.status_file(self.cfg)
        files.write_text(
            path,
            "- **Last run:** 2026-12-23 07:04, 4 roles added\n- **Watcher:** last checked the board at 2026-12-24 "
            f"16:40. Drafting and adding are waiting: {SIGNED_OUT}\n\nRuns are due every day at 07:00.\n",
        )
        lines = status.status_lines(path)
        self.assertEqual(status.when_said(lines[status.LAST_RUN]), datetime(2026, 12, 23, 7, 4))
        self.assertEqual(status.when_said(lines[status.WATCHER]), datetime(2026, 12, 24, 16, 40))


class EveryAdvertLeftOut(unittest.TestCase):
    """A run says when one of your settings let nothing through."""

    def stats(
        self, setting: str = "advert_must_mention", kept_out: int = 4, others: int = 30, **more: Any
    ) -> dict[str, Any]:
        """A run that left out `others` for two rules each, and `kept_out` for this setting alone."""
        adverts, discards, found = [], [], []
        for i in range(kept_out + others):
            job = {
                "src": "ashby",
                "co": "Kelp",
                "title": "Engineer",
                "loc": "Remote",
                "url": f"https://jobs.example.com/{i}",
            }
            one = gate.Broken("one", setting)
            adverts.append(job)
            found.append([one] if i < kept_out else [gate.Broken("closed", "", ("Remote",)), one])
            discards.append(job | {"rule": found[-1][0].rule})
        self.enterContext(
            mock.patch.object(
                publish, "every_rule", side_effect=lambda _cfg, drops, _all: zip(drops, found, strict=False)
            )
        )
        return {"collected": 900, "gated": 0, "dropped": {}, "discards": discards, "adverts": adverts} | more

    def test_the_setting_that_alone_kept_out_the_most_is_named(self) -> None:
        self.assertEqual(
            publish.nothing_through(CFG, self.stats()),
            "None of the 34 adverts with a title of yours got through your rules. 4 of them would have, but for "
            "advert_must_mention. If that is wrong, change it in config.toml.",
        )

    def test_a_setting_that_a_part_of_init_asks_for_names_that_part(self) -> None:
        for setting, part in (
            ("salary_floor", "init --only jobs."),
            ("title_exclude", "init --only jobs."),
            ("office_days_max", "init."),
        ):
            with self.subTest(setting):
                self.assertTrue(
                    publish.nothing_through(CFG, self.stats(setting)).endswith(f"run {files.program()} {part}")
                )

    def test_of_many_adverts_only_the_first_are_read(self) -> None:
        with mock.patch.object(publish, "RULES_READ", 30):
            self.assertIn("At least 4 of them", publish.nothing_through(CFG, self.stats()))

    def test_with_none_of_your_titles_at_all_it_says_so(self) -> None:
        discards = [{"rule": "title"}] * 900
        self.assertIn("rolecrawl init asks for the titles", publish.nothing_through(CFG, self.stats(discards=discards)))

    def test_an_excluded_title_is_no_missing_title(self) -> None:
        said = [{"rule": "title", "matched": [{"by": "title", "setting": "title_exclude", "words": ["senior"]}]}] * 900
        self.assertNotIn("has a title of yours", publish.nothing_through(CFG, self.stats(discards=said)))

    def test_it_says_nothing_when_that_is_no_wonder(self) -> None:
        cases: dict[str, dict[str, Any]] = {
            "one got through": {"gated": 1},
            "one did on an earlier day": {"dropped": {"already seen": 1}},
            "the rest are closed to you": {"kept_out": 0},
            "few adverts": {"others": 5},
        }
        for why, run in cases.items():
            with self.subTest(why):
                self.assertEqual(publish.nothing_through(CFG, self.stats(**run)), "")


class TheAI(Fixture):
    """Which AI does the work, by its own name, what it costs, and whether it can be reached as you."""

    def test_each_ai_is_named_with_the_work_it_does(self) -> None:
        for chosen, says in (
            ({}, "Claude. "),
            ({"ai_provider": "anthropic"}, "Claude (paid by use). $0.00 this month, "),
            ({"ai_provider": "codex"}, "ChatGPT, with no company research. "),
            ({"draft_provider": "gemini"}, "Claude, with Gemini (paid by use) for drafts. $0.00 this month, "),
            (
                {"research_provider": "openai", "draft_provider": "openai"},
                "Claude, with OpenAI (paid by use) for research and drafts. $0.00 this month, ",
            ),
            ({"ai_provider": "ollama", "review_model": "m"}, "Ollama, with no company research. "),
        ):
            with self.subTest(says):
                self.assertEqual(status.ai_words(self.cfg | chosen), f"{says}0 of 400 calls used today")

    def test_the_cost_is_said_when_an_ai_is_paid_by_use(self) -> None:
        cfg = self.cfg | {"ai_provider": "openai"}
        usage = self.state / "usage.json"
        for record, budget, says in (
            ('{"%s": {"usd": 3.1}}', 0, "OpenAI (paid by use). $3.10 this month, 0 of 400 calls used today"),
            ('{"%s": {"usd": 3.1}}', 20, "OpenAI (paid by use). $3.10 of $20.00 this month, 0 of 400 calls used today"),
            ('{"%s": {"usd": null}}', 20, "OpenAI (paid by use). 0 of 400 calls used today"),
        ):
            with self.subTest(record=record, budget=budget):
                files.write_text(usage, record % llm.month())
                self.assertEqual(status.ai_words(cfg | {"monthly_budget": budget}), says)
        self.assertEqual(status.cost(self.cfg | {"monthly_budget": 20}), (None, None))  # a plan costs nothing by use

    def test_an_ai_with_no_key_is_named_with_the_part_that_asks_for_it(self) -> None:
        self.save_config('ai_provider = "gemini"', 'review_model = ""', 'draft_model = ""', 'research_model = ""')
        no_keys = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
        with mock.patch.dict(os.environ, no_keys, clear=True):
            said = " ".join(self.screen().split())
        self.assertTrue(said.startswith("1 thing needs you"), said)
        self.assertIn("rolecrawl init --only ai, which sets up this AI with you, or another.", said)
        self.assertNotIn("Claude", said)

    def test_one_that_is_signed_out_is_said_once_for_the_run_the_cards_and_the_look(self) -> None:
        self.card("Brightwell", names.TO_DRAFT)
        said = "ChatGPT is signed out. To fix it, run `codex login`."
        self.lines |= {
            WAITING: f"since 2026-12-24 16:40, {said}",
            status.LAST_ATTEMPT: f"2026-12-24 07:01, stopped: {said}",
        }
        with mock.patch.object(llm, "signed_out", return_value=llm.SignInError(said)):
            screen = " ".join(self.screen().split())
        self.assertTrue(screen.startswith("1 thing needs you"), screen)
        self.assertEqual(screen.count("signed out"), 1)

    def test_a_look_that_takes_too_long_holds_up_nothing(self) -> None:
        go_on = threading.Event()
        self.addCleanup(go_on.set)
        with (
            mock.patch.object(llm, "signed_out", side_effect=lambda *_: wait_for(go_on)),
            mock.patch.object(status, "ANSWER_WITHIN", 0.2),
        ):
            self.assertIsNone(status.in_time(status.beside(lambda: status.no_ai(self.cfg))))

    def test_a_stop_in_work_done_beside_the_rest_is_said_and_never_taken_for_a_slow_vault(self) -> None:
        with (
            mock.patch.object(status, "no_evidence", side_effect=SystemExit("market-pay.toml has a mistake")),
            self.assertRaisesRegex(SystemExit, "market-pay"),
        ):
            status.Vault(self.cfg).read_in_time()

    def test_a_script_gets_each_ai_and_the_cost(self) -> None:
        self.save_config(
            'ai_provider = "ollama"',
            'review_model = "m"',
            'draft_provider = "openai"',
            "monthly_budget = 20",
        )
        files.write_text(self.state / "usage.json", json.dumps({llm.month(): {"usd": 1.25}}))
        said = self.fields()["ai"]
        self.assertEqual(
            (said["review"]["provider"], said["research"], said["drafts"]["provider"]), ("ollama", None, "openai")
        )
        self.assertEqual((said["cost_this_month"], said["monthly_budget"]), (1.25, 20))


class YourOwnLists(Fixture):
    """A mistake in a list of your own is named, and stops nothing of the rest that `status` says."""

    MISTAKES: ClassVar = {  # a list, what your copy holds, and what is said of it
        "places": ("countries = [", "a mistake on line 1: the list there lacks a closing bracket, a comma or a quote."),
        "hosts": ("default_gap = fast", "a mistake on line 1: the value is missing or miswritten."),
        "market-pay": ("pages = [", "a mistake on line 1: the list there lacks a closing bracket, a comma or a quote."),
        "tools": ('tools = "Rust"', "tools as one value in place of tools as a list."),
        "gap-labels": ("[gaps]", "no [same_tool]."),
        "models": ('[prices.openai]\n"a" = { input = "2.0" }', "a price that is not a number, for a of openai."),
    }

    def setUp(self) -> None:
        super().setUp()
        self.mine = self.root / "mine"
        (self.mine / "data").mkdir(parents=True)
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(self.mine)}))
        self.enterContext(mock.patch.dict(files.left_out))  # for `status` alone, and never for the tests after it

    def save(self, name: str, text: str = "") -> Path:
        """Your own copy of a list, with a mistake unless `text` is given."""
        path = self.mine / "data" / f"{name}.toml"
        files.write_text(path, f"{text or self.MISTAKES[name][0]}\n")
        return path

    def typed(self, *args: str, without: str = "") -> subprocess.CompletedProcess[str]:
        """A command in a process of its own, as most lists are read when their module is loaded.

        It has a home of its own and finds no program there, so no AI. `without` is a variable that it is not given.
        """
        self.screen()  # which writes Status.md
        (nothing := self.root / "programs").mkdir(exist_ok=True)
        here = {name: str(nothing) for name in ("PATH", "HOME", "USERPROFILE", "NVM_DIR")}
        here |= {"XDG_STATE_HOME": str(self.state), "PYTHONPATH": str(files.SHIPPED.parent)}
        return subprocess.run(
            [sys.executable, "-c", "from rolecrawl import cli; cli.main()", *args],
            env={name: value for name, value in (os.environ | here).items() if name != without},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )

    def test_a_mistake_in_any_of_them_is_named_and_the_rest_is_still_said(self) -> None:
        self.card("Brightwell", names.SHORTLISTED)
        for name, (_, said) in self.MISTAKES.items():
            path = self.save(name)
            with self.subTest(name):
                done = self.typed("status", "--json")
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                found = json.loads(done.stdout)
                self.assertIs(found["ok"], False)
                (problem,) = found["problems"]
                self.assertEqual(problem["what"], f"{ui.short(path)} has {said}")
                self.assertRegex(problem["fix"], "^(Correct it in|Write it as|Text goes in) ")
                self.assertEqual(found["board"], {names.SHORTLISTED: 1})
                self.assertTrue(found["last_run"] and found["ai"])
            path.unlink()

    def test_two_with_a_mistake_are_both_named(self) -> None:
        both = [self.save("hosts"), self.save("places")]  # without which nothing of rolecrawl can be loaded
        done = self.typed("status")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        for path in both:
            self.assertIn(f"{ui.short(path)} has a mistake on line 1", " ".join(done.stdout.split()))
        self.assertRegex(done.stdout, r"Last run +.* at 07:04: 4 roles added")

    def test_every_other_command_that_needs_one_still_stops_for_it(self) -> None:
        for name in ("hosts", "places"):
            path = self.save(name)
            for command in (("doctor",), ("why", "Brightwell")):
                with self.subTest(name, command=command):
                    done = self.typed(*command)
                    self.assertEqual((done.returncode, done.stdout), (1, ""))
                    self.assertIn(f"{ui.short(path)} has {self.MISTAKES[name][1]}", done.stderr)
            path.unlink()

    def live_in_kenya(self) -> tuple[tuple[str, ...], str]:
        """Settings with a country and a currency that only your own places.toml has, and what that holds."""
        shipped = (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8")
        ireland = files.read_toml(files.SHIPPED / "data/places.toml")["countries"]["Ireland"] | {"currency": "KES"}
        kenya = "".join(f"{line} = {files.toml_value(value)}\n" for line, value in ireland.items())
        kes = "[currencies.KES]\npattern = 'KSh'\nsymbol = \"KSh\"\nusd = 0.0077\n"
        mine = ('country = "Kenya"', 'currency = "KES"', "fx_to_usd = { KES = 0.008 }")
        self.save_config(*mine)
        return mine, f"{shipped}\n{kes}\n[countries.Kenya]\n{kenya}"

    def test_a_country_from_a_list_with_a_mistake_is_not_called_a_mistake_in_your_settings(self) -> None:
        mine, yours = self.live_in_kenya()
        self.save("places", yours)
        self.assertEqual(json.loads(self.typed("status", "--json").stdout)["problems"], [])
        path = self.save("places", f"{yours}\nregions = [")
        for more, wrong in (((), []), (("office_days_max = 9",), ["office_days_max"])):
            self.save_config(*mine, *more)
            with self.subTest(wrong):
                done = self.typed("status", "--json")
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                said = [p["what"] for p in json.loads(done.stdout)["problems"]]
                named = [f"{ui.short(self.config)} has a mistake, in: {name}." for name in wrong]
                self.assertEqual([what for what in said if "places.toml" not in what], named)
                self.assertEqual(sum(ui.short(path) in what for what in said), 1)

    def test_nor_is_it_when_the_ai_cannot_be_asked_either(self) -> None:
        path = self.save("places", f"{self.live_in_kenya()[1]}\nregions = [")
        done = self.typed("status", "--json", without="ROLECRAWL_NO_AI")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        places, claude = (p["what"] for p in json.loads(done.stdout)["problems"])
        self.assertIn(ui.short(path), places)
        self.assertRegex(claude, "^Claude Code .* is missing")

    def test_your_settings_are_read_once_and_no_part_of_it_reads_them_again(self) -> None:
        self.card("Brightwell", names.TO_DRAFT)
        self.save("tools")
        with (
            ai_allowed(),
            mock.patch.object(ai_program, "find", side_effect=ai.Failed(ai.Fault.MISSING)),
            mock.patch.object(settings_file, "read_config", side_effect=SystemExit("a second reading")),
        ):
            said = " ".join(self.screen().split())
        self.assertIn("2 things need you", said)
        self.assertRegex(said, r"Last run +today at 07:04")

    def test_a_list_left_open_over_several_lines_says_where_to_correct_it(self) -> None:
        path = self.save("tools", 'tools = [\n  "Rust",\n  "Go"\nalso_words = []')
        (found,) = status.mistaken_lists()
        self.assertRegex(found.what, "the list that starts on line 1: .* That was noticed on line 4[.]$")
        self.assertEqual(found.fix, f"Correct it in {ui.short(path)}.")

    def test_a_setting_left_open_over_several_lines_says_what_to_do_too(self) -> None:
        file = self.root / "config.toml"
        files.write_text(file, 'job_titles = [\n  "Engineer"\nskills = []\n')
        with mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(file)}):
            _, (found,) = status.trouble()
        self.assertRegex(found.what, "the list that starts on line 1: .* That was noticed on line 3[.]$")
        self.assertEqual(found.fix, "The runs stop until you correct it there.")

    def test_a_file_that_rolecrawl_reads_only_as_it_ships_needs_nothing(self) -> None:
        for name in ("companies.json", "sample-letter.toml"):
            files.write_text(self.mine / "data" / name, "[")
        self.assertEqual((status.mistaken_lists(), files.overrides()), ([], []))

    def test_whatever_a_list_holds_neither_a_run_nor_a_look_of_the_watcher_ends_for_it(self) -> None:
        self.save("models", "models = []")
        self.save("tools", f"tools = {'[' * 5000}{']' * 5000}")  # deeper than Python's reader of TOML goes
        nobody_expected = mock.patch.object(files, "reference", side_effect=RecursionError)
        for case in (contextlib.nullcontext(), nobody_expected):
            with self.subTest(case), case:
                files.leave_out_mistaken_lists()
                files.left_out.clear()
                for note in (
                    status.write_status(self.cfg, "2026-12-24 07:04", 1),
                    status.write_watcher_status(self.cfg, "2026-12-24 16:50", []),
                ):
                    said = note.read_text(encoding="utf-8")
                    self.assertTrue(said.startswith("**Needs you:** 2 things.\n"), said)
                    for name in ("models", "tools"):
                        self.assertIn(f"- **Your copy of data/{name}.toml:** ", said)

    def test_the_status_note_names_them_too_until_they_are_put_right(self) -> None:
        status.write_status(self.cfg, "2026-12-24 07:04", 1)
        paths = [self.save("gap-labels"), self.save("tools")]
        note = status.write_watcher_status(self.cfg, "2026-12-24 16:50", []).read_text(encoding="utf-8")
        self.assertTrue(note.startswith("**Needs you:** 2 things.\n"), note)
        for path in paths:
            self.assertRegex(note, rf"- \*\*Your copy of data/{path.name}:\*\* .* has .*Write it as in ")
            path.unlink()
        note = status.write_watcher_status(self.cfg, "2026-12-24 16:55", []).read_text(encoding="utf-8")
        self.assertTrue(note.startswith("Nothing needs you."), note)

    def test_one_that_also_stopped_a_run_or_the_ai_is_named_once(self) -> None:
        self.save("models", 'prices = [\n  "a"\nb = 1')  # said in two sentences, of which neither is a fix
        (why,) = status.mistakes_in("data/models.toml")
        self.card("Brightwell", names.TO_DRAFT)
        away, last = status.no_ai(self.cfg), {status.LAST_RUN: self.lines[status.LAST_RUN]}
        self.assertIsNotNone(away)
        for lines, ai_away in (
            ({}, away),
            ({WAITING: f"since 2026-12-24 16:40, {why}"}, None),
            ({status.LAST_ATTEMPT: f"2026-12-24 07:01, stopped: {why}"}, None),
        ):
            self.lines = last | lines
            with self.subTest(lines=lines):
                found = self.standing(ai_away=ai_away).problems
                self.assertEqual([p.label for p in found], ["Your copy of data/models.toml"])

    def test_a_line_that_your_own_country_lacks_is_named_and_one_that_another_lacks_is_not(self) -> None:
        shipped = (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8")
        lines = {
            "code": "KE",
            "short": "Kenya",
            "region": "Europe",
            "places": ["Nairobi"],
            "eu": False,
            "currency": "EUR",
        }
        for lacks in ("", "eu", "currency"):
            kenya = "".join(f"{line} = {files.toml_value(what)}\n" for line, what in lines.items() if line != lacks)
            path = self.save("places", f"{shipped}\n[countries.Kenya]\n{kenya}")
            stop = f"{ui.short(path)} has no line for {lacks} in [countries.Kenya]."
            for home in ("Ireland", "Kenya"):
                self.save_config(f'country = "{home}"')
                with self.subTest(lacks, home=home):
                    done = self.typed("status", "--json")
                    self.assertEqual((done.returncode, done.stderr), (0, ""))
                    said = [p["what"] for p in json.loads(done.stdout)["problems"]]
                    self.assertEqual(said, [stop] if lacks and home == "Kenya" else [])

    def test_a_country_that_no_list_has_is_still_a_mistake_in_your_settings(self) -> None:
        self.save_config('country = "Nowhere"')
        self.save("tools")
        self.save("places", (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8"))
        said = " ".join(self.screen().split())
        self.assertIn("has a mistake, in: country.", said)
        self.assertIn("tools.toml has tools as one value", said)

    def test_before_a_setup_they_are_named_beside_what_sets_up(self) -> None:
        self.config.unlink()
        self.save("tools")
        said = " ".join(self.screen().split())
        self.assertIn("2 things need you", said)
        self.assertIn(status.NOT_SET_UP_HERE, said)
        self.assertIn("tools.toml has tools as one value", said)


class DamagedFiles(Fixture):
    """A saved file that stops a run is named before one stops for it, and so is a job board that no run can read."""

    def test_each_is_named_with_what_to_do_and_one_repair_ends_it(self) -> None:
        for name, right in (("companies.json", "[]"), ("seen.json", "[]"), ("source_health.json", "{}")):
            path = saved_files.saved(name)
            files.write_text(path, '["half')
            with self.subTest(name), self.assertRaises(saved_files.DamagedError) as stop:
                saved_files.load_state(name, [])
            why = str(stop.exception)
            status.write_status(self.cfg, "2026-12-24 07:01", None, problem=why)
            last = {status.LAST_RUN: self.lines[status.LAST_RUN]}
            for lines in (last, status.status_lines(status.status_file(self.cfg)) | last):  # and once it stopped a run
                self.lines = lines
                p = self.problem()
                self.assertEqual((p.label, f"{p.what} {p.fix}"), (name, why.replace(", so this stopped", "")))
            files.write_text(path, right)
            self.assertEqual(self.standing().problems, [])

    def test_one_that_is_fetched_again_needs_nobody(self) -> None:
        for name in saved_files.FETCHED_AGAIN:
            files.write_text(saved_files.saved(name), '["half')
        with self.assertNoLogs("rolecrawl", "WARNING"):
            self.assertEqual(self.standing().problems, [])

    def test_one_that_holds_nothing_of_use_is_damaged_too(self) -> None:
        every = {*saved_files.LOST_WITHOUT, "feeds.json", "source_health.json", "watch.json"}
        for held in ("null", "3"):
            for name in every:
                files.write_text(saved_files.saved(name), held)
            self.assertEqual({p.label for p in self.standing().problems}, every)

    def test_a_file_there_that_rolecrawl_did_not_save_is_none_of_its_business(self) -> None:
        for name in ("seen copy.json", "mine.json"):
            for folder in (saved_files.STATE, saved_files.saved("companies.json").parent):
                files.write_text(folder / name, '["half')
        self.assertEqual(self.standing().problems, [])

    def test_they_are_named_while_the_settings_have_a_mistake(self) -> None:
        self.save_config("office_days_max = 9")
        files.write_text(saved_files.saved("seen.json"), "[")
        self.assertIn("seen.json is damaged and cannot be read.", " ".join(self.screen().split()))

    def test_a_job_board_that_no_run_can_read_is_named_with_the_platforms_that_there_are(self) -> None:
        path = saved_files.saved("companies.json")
        rows = [("ashby", "acme"), ("ashbyy", "bolt"), ("lever", "a b"), ("careers", "https://core.example/jobs")]
        files.write_text(path, json.dumps([{"ats": ats, "slug": slug} for ats, slug in rows]))
        p = self.problem()
        self.assertEqual(p.what, f"{ui.short(path)} has 2 job boards that no run can read: ashbyy/bolt; lever/a b.")
        for platform in names.PLATFORMS.keys() - {"careers"}:
            self.assertIn(platform, p.fix)


class TheCommand(Fixture):
    """What `status` prints, and that it answers whatever is wrong."""

    def test_every_line_fits_the_terminal(self) -> None:
        self.card("Brightwell", names.TO_DRAFT)
        self.lines[WAITING] = f"since 2026-12-24 16:40, {SIGNED_OUT}"
        for columns in (80, 50):
            with self.subTest(columns=columns):
                said = self.screen(columns=columns, terminal=True)
                paths = (ui.short(self.vault), ui.short(self.logs), ui.short(settings_file.config_path()))
                long = [x for x in said.splitlines() if len(x) > columns and not any(p in x for p in paths)]
                self.assertEqual(long, [])

    def test_a_script_gets_each_field(self) -> None:
        self.card("Brightwell", names.TO_DRAFT)
        said = self.fields()
        self.assertEqual(sorted(said), ["ai", "board", "last_run", "next_run", "ok", "problems", "watcher"])
        self.assertEqual((said["ok"], said["board"], said["watcher"]), (True, {"To draft": 1}, "running"))
        for at, meant in ((said["last_run"], "2026-12-24T07:04:00"), (said["next_run"], "2026-12-25T07:00:00")):
            self.assertRegex(at, re.escape(meant) + r"[+-]\d\d:\d\d$")
        self.assertEqual(said["ai"]["review"], {"provider": "claude-code", "model": self.cfg["review_model"]})
        self.assertEqual((said["ai"]["calls_today"], said["ai"]["calls_limit"]), (0, 400))

    def test_with_no_settings_it_names_init_and_exits_0(self) -> None:
        with mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(self.root / "none.toml")}):
            self.assertIn("rolecrawl is not set up here yet.", self.screen())
            said = self.fields()
        self.assertEqual((said["ok"], said["last_run"], said["ai"], said["board"]), (False, None, None, None))

    def test_a_mistake_is_quoted_on_the_screen_alone(self) -> None:
        file = self.root / "config.toml"
        files.write_text(file, 'vault = "/x"\nsalary_floor = "Brightwell"\n')
        with mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(file)}):
            self.assertIn("salary_floor: ", self.screen())
            said = self.screen("--json")
        self.assertRegex(said, "has a mistake, in: .*salary_floor")
        self.assertNotIn("Brightwell", said)

    def test_a_file_that_is_no_toml_is_said_with_its_line(self) -> None:
        file = self.root / "config.toml"
        files.write_text(file, 'vault = "/x\n')
        with mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(file)}):
            self.assertIn("line 1", self.screen())

    def test_a_step_that_init_has_left_is_named_and_stops_nothing(self) -> None:
        with mock.patch.object(relocate, "pending", return_value=True):
            self.assertIn("rolecrawl init to move them", self.screen())
        index = self.card("Brightwell", names.TO_DRAFT)
        files.write_text(index.with_name("Research.md"), "---\n---\n")  # as before each role had two more notes
        said = self.screen()
        self.assertIn("rolecrawl init to convert them", said)
        self.assertRegex(said, r"Last run +today at 07:04")

    def test_no_note_that_is_only_in_the_cloud_is_read_for_a_step_that_init_has_left(self) -> None:
        index = self.card("Brightwell", names.TO_DRAFT)
        with only_in_cloud({index}) as read:
            said = self.screen()
        self.assertIn("1 note is only in the cloud", said)
        self.assertNotIn(index, read)  # a read may download it

    def test_a_look_at_how_things_stand_writes_nothing(self) -> None:
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        note = status.status_file(self.cfg)
        with mock.patch.object(unfinished_notes, "finish_writes") as finish:
            self.screen()
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p != note}, before)
        self.assertEqual([p for p in self.state.rglob("*") if p.is_file()], [work_marks._work_file("watcher")])
        finish.assert_not_called()

    def test_a_count_of_calls_that_cannot_be_read_is_said(self) -> None:
        files.write_text(self.state / "usage.json", "not JSON")
        self.assertIn("Today's calls are not known", self.standing().ai)


if __name__ == "__main__":
    unittest.main()
