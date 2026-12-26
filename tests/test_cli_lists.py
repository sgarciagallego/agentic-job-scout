"""A list of your own with a mistake stops a run or the watcher before any work, and is told where you look for it."""

from __future__ import annotations

import errno
import http.server
import importlib
import json
import os
import re
import subprocess
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from unittest import mock

from rolecrawl import cli, files, notify, roles, run, saved_files, settings_file, status, ui, vault_files, watch

from .support import LocalServer
from .test_status import Fixture

STARTS = (("run",), ("run", "--dry-run"), ("run", "--no-review"), ("watch",), ("watch", "--once"))
# What a run and the watcher read before they can do any work, so a mistake there stops them
NEEDS = {"run": ("hosts", "market-pay", "places"), "watch": ("hosts", "market-pay", "places", "tools")}
BROKEN = "nothing = ["  # a mistake in any list, whatever it holds

# Starts each command in a package that is loaded anew, as a process of its own loads it. Where the work of a run or of
# the watcher would begin, it notes so and ends. It also notes each list whose shipped copy was asked for in place of
# yours, by a look of its own at files.reference.
CHILD = r"""
import contextlib, importlib, io, json, logging, sys, types

def tried(command):
    for name in [n for n in sys.modules if n.partition(".")[0] == "rolecrawl"]:
        del sys.modules[name]
    logging.root.handlers.clear()
    from rolecrawl import cli, files
    lent, began, plain = set(), [], files.reference

    def reference(name):
        if name in files.left_out:
            lent.add(name)
        return plain(name)

    def begin(*_args, **_more):
        began.append(sorted(files.left_out))
        raise KeyboardInterrupt

    def load(name, *more):
        module = importlib.import_module(name, *more)
        for work in ("run", "whole_run", "watch", "look_for_companies"):
            if name in ("rolecrawl.run", "rolecrawl.watch") and hasattr(module, work):
                if callable(getattr(module, work)):
                    setattr(module, work, begin)
        return module

    files.reference, cli.importlib = reference, types.SimpleNamespace(import_module=load)
    said, code = io.StringIO(), 0
    with contextlib.redirect_stderr(said), contextlib.redirect_stdout(said):
        try:
            cli.main(command)
        except SystemExit as e:
            code = e.code
    return {"began": began, "lent": sorted(lent), "code": code, "said": said.getvalue()}

print(json.dumps([tried(command) for command in json.loads(sys.argv[1])]))
"""


class Lists(Fixture):
    """The fixture of Status.md, with a home whose lists can hold mistakes, and commands that nobody watches."""

    def setUp(self) -> None:
        super().setUp()
        self.stop_watcher()  # so that one can start here
        self.mine = self.root / "mine"
        (self.mine / "data").mkdir(parents=True)
        self.enterContext(mock.patch.dict(os.environ, {"ROLECRAWL_HOME": str(self.mine)}))
        self.enterContext(mock.patch.dict(files.left_out))
        self.saved = self.state / "rolecrawl"  # where a command started below has its own files
        self.saved.mkdir()
        self.enterContext(mock.patch.object(saved_files, "STATE", self.saved))
        self.note = status.status_file(self.cfg)

    def save(self, name: str, text: str = BROKEN) -> Path:
        path = self.mine / "data" / f"{name}.toml"
        files.write_text(path, f"{text}\n")
        return path

    def remembered(self) -> dict[str, Any]:
        """What this computer keeps of the lists that it told you about."""
        found: dict[str, Any] = saved_files.load_state("notices.json", {}).get("lists", {})
        return found

    def env(self) -> dict[str, str]:
        (nothing := self.root / "programs").mkdir(exist_ok=True)
        here = {name: str(nothing) for name in ("PATH", "HOME", "USERPROFILE", "NVM_DIR")}
        return os.environ | here | {"XDG_STATE_HOME": str(self.state), "PYTHONPATH": str(files.SHIPPED.parent)}

    def python(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args],
            env=env or self.env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )


class NothingStartsWithTheWrongList(Lists):
    """A run or a look of the watcher never works with the list that ships in place of your own that has a mistake."""

    def tried(self, name: str) -> list[dict[str, Any]]:
        done = self.python("-c", CHILD, json.dumps(STARTS), env=self.env() | {"ROLECRAWL_HOME": str(self.root / name)})
        self.assertEqual((done.returncode, done.stderr), (0, ""), name)
        found: list[dict[str, Any]] = json.loads(done.stdout)
        return found

    def test_with_a_mistake_in_any_list_each_command_stops_before_its_work_or_needs_none_of_it(self) -> None:
        for name in files.LISTS:
            (self.root / name / "data").mkdir(parents=True)
            files.write_text(self.root / name / "data" / f"{name}.toml", f"{BROKEN}\n")
        with ThreadPoolExecutor(3) as pool:
            tries = dict(zip(files.LISTS, pool.map(self.tried, files.LISTS), strict=True))
        for name, found in tries.items():
            words = f"{ui.short(self.root / name / 'data' / f'{name}.toml')} has a mistake on line 1"
            for command, came in zip(STARTS, found, strict=True):
                with self.subTest(name, command=command, came=came):
                    if name in NEEDS[command[0]]:
                        self.assertEqual((came["began"], came["code"]), ([], 1))
                        self.assertIn(words, came["said"])
                    else:  # it works as it does today, and stops as today if it comes to need the list after all
                        self.assertEqual((came["began"], came["lent"]), ([[]], []))
                        self.assertNotIn(words, came["said"])

    def test_with_every_list_right_each_command_begins_its_work(self) -> None:
        (self.root / "right" / "data").mkdir(parents=True)
        for command, came in zip(STARTS, self.tried("right"), strict=True):
            with self.subTest(command):
                self.assertEqual((came["began"], came["lent"]), ([[]], []))

    def test_whatever_becomes_of_telling_you_nothing_of_the_command_is_started(self) -> None:
        said = SystemExit("hosts is wrong")
        for came, ends in (
            (None, said),
            (OSError(), OSError()),
            (SystemExit(0), SystemExit(0)),
            (ui.ReaderGoneError(), ui.ReaderGoneError()),
        ):
            command = mock.Mock(**{"cannot_start.side_effect": came})
            with (
                self.subTest(came),
                mock.patch.object(importlib, "import_module", return_value=command),
                mock.patch.object(cli, "make_ready"),
                mock.patch.object(files, "list_problems", side_effect=lambda name: [f"{name} is wrong"]),
                mock.patch.object(files, "own_lists", return_value=["hosts", "tools"]),
                mock.patch.object(files, "_lent", {"hosts"}),
                mock.patch.object(sys, "argv"),
                self.assertRaises(type(ends)) as stop,
            ):
                cli.run("run", "run", "main", [])
            self.assertEqual(stop.exception.args, ends.args)
            command.cannot_start.assert_called_once_with({"hosts": "hosts is wrong"})
            command.main.assert_not_called()


class Sent(http.server.BaseHTTPRequestHandler):
    """Takes what is sent to notify_url and heartbeat_url."""

    def do_GET(self) -> None:
        text = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        self.server.sent.append((self.path, text))  # type: ignore[attr-defined]
        self.send_response(200)
        self.end_headers()

    do_POST = do_GET  # noqa: N815 - the names http.server looks for

    def log_message(self, *_args: Any) -> None:
        pass


class ToldOfAStop(Lists):
    """Started by the schedule, as nobody sees the terminal then: Status.md, one alert and the heartbeat say it."""

    MISTAKES: ClassVar = {  # what your copy holds, and the name in it that no alert may have
        "hosts": '[gaps]\n"zephyrine.example" = []',
        "market-pay": 'country = "Zephyrine"',
        "places": "[countries.Zephyrine]\ncode = 1",
        "tools": 'tools = "Zephyrine"',
    }
    BY_SCHEDULE: ClassVar = {"run": ("run",), "watch": ("watch", "--runs")}
    TITLE = "rolecrawl: your lists need fixing"

    def setUp(self) -> None:
        super().setUp()
        self.server = self.enterContext(LocalServer(("127.0.0.1", 0), Sent))
        self.server.sent = self.sent = list[tuple[str, str]]()  # type: ignore[attr-defined]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.at = f"http://127.0.0.1:{self.server.server_port}"
        self.save_config(*self.addresses())
        files.write_text(self.note, "".join(f"- **{k}:** {v}\n" for k, v in self.lines.items()))

    def addresses(self) -> tuple[str, str]:
        return f'notify_url = "{self.at}/alert"', f'heartbeat_url = "{self.at}/beat"'

    def start(self, *args: str) -> str:
        """Start a command as the schedule does, and give what it wrote to its log or the journal."""
        env = {k: v for k, v in self.env().items() if k != "ROLECRAWL_NO_ALERTS"}
        done = self.python("-m", "rolecrawl", *args, env=env)
        self.assertEqual((done.returncode, done.stdout), (1, ""), done.stderr)
        return done.stderr

    def alerts(self) -> list[tuple[str, str]]:
        """The title and the message of each alert so far."""
        said = [json.loads(text) for path, text in self.sent if path == "/alert"]
        return [(each["title"], each["message"]) for each in said]

    def beats(self) -> list[str]:
        return [f"{path}: {text}" for path, text in self.sent if path != "/alert"]

    def look(self) -> str:
        """Status.md after the next look of a watcher that could start."""
        self.now = datetime.now()  # as the commands above are of today
        status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
        return self.said_now()

    def said_now(self) -> str:
        return self.note.read_text(encoding="utf-8")

    def test_the_watcher_says_it_at_the_top_of_the_note_and_in_one_alert_however_often_it_is_started(self) -> None:
        for name in NEEDS["watch"]:
            with self.subTest(name):
                self.sent.clear()
                path = self.save(name, self.MISTAKES[name])
                said = self.start("watch", "--runs").splitlines()[-1]
                note = self.said_now()
                self.assertRegex(note, rf"\A\*\*Needs you:\*\* .*\n\n- \*\*Your copy of data/{name}\.toml:\*\* ")
                words = said.removeprefix("✗ ").removeprefix("x ")
                self.assertTrue(words.startswith(f"{ui.short(path)} has "), said)
                self.assertIn(words, status.as_said(note))
                self.assertIn(self.lines[status.LAST_RUN], note)  # what a run said is kept
                self.start("watch", "--runs")
                self.assertEqual(self.said_now(), note)
                ((title, message),) = self.alerts()
                self.assertEqual(title, self.TITLE)
                self.assertTrue(message.startswith(f"Correct {name}.toml. "), message)
                self.assertNotIn("ephyrine", message)
                self.assertEqual(self.beats(), [])  # the heartbeat is of the runs
                path.unlink()
                self.assertNotIn(f"{name}.toml", self.look())
                self.assertEqual(self.remembered(), {})

    def test_a_run_says_it_as_its_last_attempt_too_and_the_heartbeat_fails_each_time(self) -> None:
        for name in NEEDS["run"]:
            with self.subTest(name):
                self.sent.clear()
                path = self.save(name, self.MISTAKES[name])
                said = self.start("run").splitlines()[-1]
                note = self.said_now()
                self.assertRegex(note, rf"\A\*\*Needs you:\*\* .*\n\n- \*\*Your copy of data/{name}\.toml:\*\* ")
                (attempt,) = re.findall(
                    r"- \*\*Last attempt:\*\* \d{4}-\d\d-\d\d \d\d:\d\d, stopped: (.*) %%computer \w+%%", note
                )
                self.assertIn(status.as_said(attempt), said)
                self.assertIn(self.lines[status.LAST_RUN], note)
                self.start("run")
                ((title, message),) = self.alerts()
                self.assertEqual(title, self.TITLE)
                self.assertTrue(message.startswith(f"Correct {name}.toml. "), message)
                self.assertEqual(len(self.beats()), 2)
                for beat in self.beats():
                    self.assertTrue(beat.startswith(f"/beat/fail: Correct {name}.toml. "), beat)
                self.assertNotIn("ephyrine", str(self.sent))
                path.unlink()
                note = self.look()
                self.assertTrue(note.startswith("Nothing needs you."), note)
                self.assertIn(attempt, note)  # which is still what happened then
                self.assertEqual(self.remembered(), {})
                self.assertEqual(self.look(), note)  # and it stays so

    def test_one_that_both_met_makes_one_alert_and_one_that_is_mended_and_broken_again_makes_another(self) -> None:
        path = self.save("hosts")
        self.start("watch", "--runs")
        self.start("run")
        self.assertEqual(len(self.alerts()), 1)
        path.unlink()
        self.look()
        self.save("hosts")
        self.start("run")
        self.assertEqual(len(self.alerts()), 2)

    def test_an_alert_that_cannot_be_sent_at_first_is_sent_at_a_later_start(self) -> None:
        self.save("hosts")
        self.save_config(
            'notify_url = "http://127.0.0.1:1/alert"'
        )  # where nothing listens, as before the network is up
        self.start("watch", "--runs")
        self.save_config(*self.addresses())
        for _ in range(3):
            self.start("watch", "--runs")
        self.assertEqual([title for title, _ in self.alerts()], [self.TITLE])

    def test_two_with_a_mistake_make_one_alert_and_both_are_said(self) -> None:
        paths = [self.save("hosts"), self.save("tools")]
        said = self.start("watch", "--runs")
        note = self.said_now()
        for path in paths:
            self.assertIn(f"{ui.short(path)} has a mistake on line 1", said)
            self.assertIn(f"- **Your copy of data/{path.name}:** ", note)
        ((_, message),) = self.alerts()
        self.assertTrue(message.startswith("Correct hosts.toml and tools.toml. "), message)

    @unittest.skipIf(sys.platform == "win32" or os.geteuid() == 0, "a folder's rights stop neither Windows nor root")
    def test_a_folder_that_your_account_cannot_open_is_said_once_and_no_list_is_blamed(self) -> None:
        folder = self.save("tools", "tools = []").parent
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        said = f"{ui.short(folder)} cannot be opened: Permission denied. Give your account access to that folder."
        for command in self.BY_SCHEDULE.values():
            self.assertTrue(self.start(*command).endswith(f" {said}\n"))
        ((_, message),) = self.alerts()
        self.assertTrue(message.startswith("The data folder of your settings cannot be opened. "), message)
        note = status.as_said(self.said_now())
        self.assertTrue(note.startswith("**Needs you:** 1 thing."), note)
        self.assertEqual(note.partition("- **Last run")[0].count(said), 1)
        folder.chmod(0o700)
        self.assertNotIn(said, self.look().partition("- **Last run")[0])

    def test_a_line_that_your_country_loses_or_gains_while_the_watcher_runs_is_seen_at_its_next_look(self) -> None:
        # This process has the shipped list loaded, as a watcher has the one from its start.
        self.save_config(*self.addresses(), 'country = "Ireland"')
        shipped = (files.SHIPPED / "data/places.toml").read_text(encoding="utf-8")
        before, header, ireland = shipped.partition("[countries.Ireland]\n")
        self.save("places", before + header + re.sub(r'(?m)^currency = "EUR"\n', "", ireland, count=1))
        self.assertIn("no line for currency in [countries.Ireland]", status.as_said(self.look()))
        self.save("places", before + header + ireland.replace('region = "Europe"', 'region = "Atlantis"', 1))
        self.assertIn("has no region 'Atlantis'", status.as_said(self.look()))
        self.save("places", shipped)
        self.assertNotIn("places.toml", self.look())

    def test_a_country_that_only_your_mistaken_list_has_keeps_nobody_from_being_told(self) -> None:
        self.save_config(*self.addresses(), 'country = "Zephyrine"', 'currency = "ZEP"', "fx_to_usd = { ZEP = 0.5 }")
        self.save("places")
        self.start("run")
        self.assertEqual(len(self.alerts()), 1)
        self.assertIn("- **Last attempt:** ", self.said_now())

    def test_wrong_settings_and_a_vault_that_is_away_are_left_as_they_were(self) -> None:
        self.save("hosts")
        before = self.said_now()
        self.save_config(*self.addresses(), "office_days_max = 9")
        for command in self.BY_SCHEDULE.values():
            self.assertIn("hosts.toml has a mistake on line 1", self.start(*command))
        self.assertEqual((self.sent, self.said_now(), self.remembered()), ([], before, {}))
        away = self.vault.rename(self.root / "away")
        self.save_config(*self.addresses())
        for command in self.BY_SCHEDULE.values():
            self.assertIn("Status.md was left as it was", self.start(*command))
        self.assertFalse(self.vault.exists())  # nothing is made in its place
        self.assertEqual(
            status.status_file(self.cfg | {"tracker_dir": away / "Job search"}).read_text(encoding="utf-8"), before
        )
        self.assertEqual((len(self.alerts()), len(self.beats())), (1, 1))

    def test_help_and_a_wrong_option_are_answered_as_ever_and_a_preview_tells_nobody(self) -> None:
        self.save("hosts")
        before = self.said_now()
        for command in ("run", "watch"):
            helped = self.python("-m", "rolecrawl", command, "--help")
            self.assertEqual((helped.returncode, helped.stderr), (0, ""))
            self.assertIn("--runs" if command == "watch" else "--dry-run", helped.stdout)
            wrong = self.python("-m", "rolecrawl", command, "--zephyrine")
            self.assertEqual(wrong.returncode, 2)
            self.assertIn("--zephyrine", wrong.stderr)
        for option in ("--dry-run", "--no-review", "-n"):
            self.start("run", option)
        self.assertEqual((self.sent, self.said_now(), self.remembered()), ([], before, {}))


class TheMemoryOfIt(Lists):
    """What was told is kept until the list is right, so that a service that starts every half minute tells once."""

    def setUp(self) -> None:
        super().setUp()
        for module in (run, watch):
            self.enterContext(mock.patch.object(module, "setup_logging"))
        self.enterContext(mock.patch.object(status, "log"))
        self.logged = self.enterContext(mock.patch.object(run, "log"))
        self.alert = self.enterContext(mock.patch.object(notify, "post", return_value=True))
        self.shown = self.enterContext(mock.patch.object(notify, "desktop", return_value=False))
        self.heartbeat = self.enterContext(mock.patch.object(notify, "heartbeat"))
        self.enterContext(mock.patch.object(status, "ask_system", return_value=self.system))
        files.write_text(self.note, "".join(f"- **{k}:** {v}\n" for k, v in self.lines.items()))

    def start(self, command: str, watched: bool = False, /, **mistakes: str) -> None:
        """A start that stops for these lists, in this process: what cli.run asks of the command."""
        for name in mistakes:
            self.save(name)
        said = {name: f"{ui.short(self.mine / 'data' / name)}.toml has {why}." for name, why in mistakes.items()}
        module = {"run": run, "watch": watch}[command]
        with (
            mock.patch("sys.argv", [command]),
            mock.patch("sys.stderr.isatty", return_value=watched, create=True),
            mock.patch.dict(files.left_out, said, clear=True),
        ):
            module.cannot_start(said)

    def told(self) -> int:
        count = self.alert.call_count
        self.alert.reset_mock()
        return count

    def test_a_list_that_is_half_mended_is_told_again(self) -> None:
        for why, new in (("no gaps", 1), ("no gaps", 0), ("no feeds", 1), ("no feeds", 0)):
            self.start("watch", hosts=why)
            self.assertEqual(self.told(), new, why)

    def test_an_alert_that_reaches_nobody_is_tried_further_and_further_apart_and_never_given_up(self) -> None:
        self.alert.return_value = False
        tried = []
        for start in range(1, 200):
            status.tell_mistaken_lists(self.cfg, {"hosts": "no gaps"}, "")
            if self.told():
                tried.append(start)
        self.assertEqual(tried, [1, 2, 5, 20, 60, 120, 180])
        self.assertEqual(self.shown.call_count, 7)

    def test_an_alert_that_reached_your_phone_is_remembered_before_the_one_on_the_screen_is_tried(self) -> None:
        meanwhile: list[Any] = []
        self.shown.side_effect = lambda *_: meanwhile.append(
            self.remembered()["hosts"][1]
        )  # as that can take 10 seconds
        self.start("watch", hosts="no gaps")
        self.assertEqual(meanwhile, [0])
        self.start("watch", hosts="no gaps")
        self.assertEqual(self.told(), 1)

    def test_a_run_tries_each_time_until_an_alert_has_reached_you(self) -> None:
        self.alert.return_value = False
        for _ in range(70):
            self.start("watch", hosts="no gaps")
        self.told()
        for reached in (False, False, True):
            self.alert.return_value = reached
            self.start("run", hosts="no gaps")
            self.assertEqual(self.told(), 1)
        for command in ("run", "watch"):
            self.start(command, hosts="no gaps")
            self.assertEqual(self.told(), 0, command)

    def test_a_run_that_starts_while_the_watcher_tells_you_sends_no_second_alert_and_systemd_neither(self) -> None:
        word = self.root / "told"

        def meanwhile(*_alert: Any) -> bool:
            self.alert.side_effect = None
            with mock.patch.dict(os.environ, {"ROLECRAWL_TOLD": str(word)}):
                self.start("run", hosts="no gaps")
            return True

        self.alert.side_effect = meanwhile
        self.start("watch", hosts="no gaps")
        self.assertEqual((self.told(), word.exists()), (1, True))
        self.start("run", hosts="no gaps")
        self.assertEqual(self.told(), 0)

    def test_it_goes_every_way_that_is_set_up_and_nowhere_when_you_want_no_alerts_of_problems(self) -> None:
        self.start("watch", hosts="no gaps")
        self.assertEqual((self.told(), self.shown.call_count), (1, 1))
        status.tell_mistaken_lists(self.cfg | {"notify_about": ["drafts"]}, {"places": "no regions"}, "")
        self.assertEqual((self.told(), self.shown.call_count), (0, 1))

    def test_one_that_reached_you_by_either_way_is_not_tried_again(self) -> None:
        for way, name in ((self.alert, "hosts"), (self.shown, "places")):
            self.alert.return_value = self.shown.return_value = False
            self.start("watch", **{name: "a mistake"})
            way.return_value = True
            for _ in range(5):
                self.start("watch", **{name: "a mistake"})
            self.assertEqual(self.told(), 2, name)

    def test_an_attempt_that_stopped_for_an_earlier_mistake_in_it_is_over_with_the_last_one(self) -> None:
        self.now = datetime.now()
        self.start("run", hosts="no gaps")
        self.start("watch", hosts="no feeds")
        note = self.note.read_text(encoding="utf-8")
        self.assertRegex(note, r"\A\*\*Needs you:\*\* 1 thing\.")  # one repair is enough for both
        (self.mine / "data" / "hosts.toml").unlink()
        said = status.standing(self.cfg, status.Vault(self.cfg).read(status.status_lines(self.note)), self.system)
        self.assertEqual(said.problems, [])  # `status` says so at once, and writes nothing
        self.assertEqual(self.remembered().keys(), {"hosts"})

    def test_a_watcher_that_cannot_start_drops_what_the_note_said_of_your_settings(self) -> None:
        self.lines[status.SETTINGS] = "config.toml has a mistake, in: country."
        files.write_text(self.note, "".join(f"- **{k}:** {v}\n" for k, v in self.lines.items()))
        self.start("watch", hosts="no gaps")
        note = self.note.read_text(encoding="utf-8")
        self.assertNotIn("in: country", note)  # they were read just now, and are right
        self.assertIn(self.lines[status.LAST_RUN], note)

    def test_a_run_that_ends_well_keeps_what_the_watcher_was_told(self) -> None:
        self.start("watch", hosts="no gaps", tools="no tools")
        (self.mine / "data" / "hosts.toml").unlink()  # and forgets that of a list which is right by then
        status.write_status(self.cfg, "2026-12-24 18:04", 2)
        self.assertEqual(self.remembered().keys(), {"tools"})
        self.start("watch", tools="no tools")
        self.assertEqual(self.told(), 1)

    def needed(self) -> list[str]:
        """What needs you now, by the note as it is."""
        vault = status.Vault(self.cfg).read(status.status_lines(self.note))
        return [p.label for p in status.standing(self.cfg, vault, self.system).problems]

    def test_a_run_that_stopped_for_a_list_is_over_once_the_list_is_right_however_old_its_file_is(self) -> None:
        self.now = datetime.now()
        shipped = (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8")
        self.start("run", hosts="no gaps")
        mended = self.save("hosts", shipped)  # an older copy put back, or its rights, leaves the time as it was
        for path in (mended, mended.parent):
            os.utime(path, (0, 0))
        self.assertEqual(self.needed(), [])
        status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
        self.assertEqual((self.remembered(), self.needed()), ({}, []))  # and it stays so

    def test_a_run_on_another_computer_that_stopped_for_its_own_list_is_not_called_over_here(self) -> None:
        self.now = datetime.now()
        self.start("run", hosts="no gaps")
        self.save("hosts", (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8"))
        with mock.patch.object(saved_files, "STATE", self.root / "another"):  # with the same paths, and its list right
            self.assertEqual(self.needed(), [status.LAST_ATTEMPT])
            status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
            self.assertEqual(self.needed(), [status.LAST_ATTEMPT])
        self.assertEqual(self.needed(), [])  # the computer that it stopped on

    def test_two_computers_that_stop_in_the_same_minute_for_the_same_list_are_told_apart(self) -> None:
        self.now, here, there = datetime.now(), self.saved, self.root / "another"
        with mock.patch.object(run, "datetime", wraps=datetime) as clock:
            clock.now.return_value = self.now
            self.start("run", hosts="no gaps")
            mine = self.note.read_text(encoding="utf-8")
            with mock.patch.object(saved_files, "STATE", there):
                self.start("run", hosts="no gaps")
        theirs = self.note.read_text(encoding="utf-8")
        mark = re.compile(r"(?m)^(- \*\*Last attempt:\*\* .*) %%computer ([0-9a-f]{6})%%$")
        (said, ours), (same, other) = mark.findall(mine)[0], mark.findall(theirs)[0]
        self.assertEqual(said, same)
        self.assertNotEqual(ours, other)
        self.save("hosts", (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8"))
        for note, state, needed in ((mine, here, []), (theirs, here, [1]), (theirs, there, []), (mine, there, [1])):
            with self.subTest(note is mine, here=state is here), mock.patch.object(saved_files, "STATE", state):
                files.write_text(self.note, note)
                self.assertEqual(self.needed(), [status.LAST_ATTEMPT] * len(needed))

    def test_a_run_that_ends_well_here_leaves_the_stop_of_another_computer(self) -> None:
        self.now, right = datetime.now(), (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8")
        with mock.patch.object(saved_files, "STATE", self.root / "another"):
            self.start("run", hosts="no gaps")
        self.save("hosts", right)
        for _ in range(2):  # and the one after it, by what the first wrote
            status.write_status(self.cfg, f"{self.now + timedelta(minutes=1):{status.WRITTEN}}", 2)
            vault = status.Vault(self.cfg).read(status.status_lines(self.note))
            s = status.standing(self.cfg, vault, self.system)
            [stop] = s.problems
            self.assertRegex(stop.what, r"^The run .* on another computer stopped\. .*hosts\.toml")
            self.assertIn("rolecrawl status there", stop.fix)
            self.assertIn("2 roles added", status.last_run_words(s))  # which is the later of the two
        for text in (*stop, status.last_run_words(s), json.dumps(status.as_json(self.cfg, s, s.problems))):
            self.assertNotIn("%", str(text))
        with mock.patch.object(saved_files, "STATE", self.root / "another"):
            status.write_status(self.cfg, f"{self.now + timedelta(minutes=2):{status.WRITTEN}}", 2)
        self.assertNotIn(status.LAST_ATTEMPT, self.note.read_text(encoding="utf-8"))

    def watcher_elsewhere(self, /, **mistakes: str) -> None:
        """A watcher on another computer of this vault that cannot start for its lists, which are right here."""
        there = mock.patch.object(saved_files, "STATE", self.root / "another")
        with there, mock.patch.object(status, "last_beat", return_value=None):
            self.start("watch", **mistakes)
        for name in mistakes:
            self.save(name, (files.SHIPPED / "data" / f"{name}.toml").read_text(encoding="utf-8"))

    def look(self) -> str:
        """The note after a look of the watcher here."""
        status.write_watcher_status(self.cfg, f"{self.now:{status.WRITTEN}}", [])
        return self.note.read_text(encoding="utf-8")

    def test_a_watcher_that_cannot_start_on_another_computer_is_said_until_it_starts_there(self) -> None:
        self.assertTrue(self.look().startswith("Nothing needs you."))
        self.watcher_elsewhere(hosts="no gaps", tools="no tools")
        for _ in range(2):  # a look here, then a run that ends well here and a look after it
            self.assertRegex(
                self.look(),
                r"\A\*\*Needs you:\*\* 1 thing\.\n\n- \*\*A watcher cannot start:\*\* it stopped at .* for hosts\.toml and "
                r"tools\.toml\. Correct them on the computer where .*rolecrawl status names them\. %%computer \w{6}%%\n\n",
            )
            s = status.standing(self.cfg, status.Vault(self.cfg).read(status.status_lines(self.note)), self.system)
            self.assertNotIn("%", f"{s.problems} {status.as_json(self.cfg, s, s.problems)}")
            status.write_status(self.cfg, f"{self.now:{status.WRITTEN}}", 2)
        with mock.patch.object(saved_files, "STATE", self.root / "another"):
            self.assertEqual(self.needed(), [])  # as its lists are right now
            self.assertTrue(self.look().startswith("Nothing needs you."))
        self.assertNotIn(status.NO_START, self.look())

    def test_a_watcher_that_is_tried_every_half_minute_writes_its_line_again_for_another_list_or_a_day_later(
        self,
    ) -> None:
        began = self.now
        self.look()
        for after, name, writes in (
            (timedelta(), "hosts", 1),
            (timedelta(minutes=1), "hosts", 0),
            (timedelta(minutes=2), "tools", 1),
            (timedelta(days=1), "tools", 0),
            (timedelta(days=1, minutes=3), "tools", 1),
        ):
            self.now = began + after
            self.look()  # by which the note is as this computer sees it
            with (
                self.subTest(after),
                mock.patch.object(vault_files, "write_note", wraps=vault_files.write_note) as write,
            ):
                for _ in range(3):
                    self.watcher_elsewhere(**{name: "no gaps"})
                self.assertEqual(write.call_count, writes)

    def test_the_line_of_a_computer_that_is_gone_is_left_out_after_two_days(self) -> None:
        self.watcher_elsewhere(hosts="no gaps")
        began, self.now = self.now, self.now + timedelta(days=2)
        self.assertIn(status.NO_START, note := self.look())
        for time in (f"{began - timedelta(minutes=2):{status.WRITTEN}}", "some time ago"):
            files.write_text(
                self.note, note.replace(f"it stopped at {began:{status.WRITTEN}}", f"it stopped at {time}")
            )
            self.assertNotIn(status.NO_START, self.look(), time)

    def test_two_computers_whose_watchers_cannot_start_write_the_note_once_each_and_not_in_turns(self) -> None:
        def older(text: str) -> str:  # a version without this line, at work on a third computer
            return re.sub(rf"(?m)^- \*\*{status.NO_START}.*\n", "", text)

        for what, ahead, between in (
            ("the same time", timedelta(), str),
            ("clocks that differ", timedelta(hours=3), str),
            ("an earlier version", timedelta(), older),
        ):
            for state in (self.saved, self.root / "another"):
                (state / "status.json").unlink(missing_ok=True)
            began = self.now
            with (
                self.subTest(what),
                mock.patch.object(vault_files, "write_note", wraps=vault_files.write_note) as write,
            ):
                for half_minutes in range(12):
                    self.now = began + half_minutes * timedelta(seconds=30)
                    self.start("watch", hosts="no gaps")
                    self.now += ahead
                    self.watcher_elsewhere(hosts="no gaps")
                    files.write_text(self.note, between(self.note.read_text(encoding="utf-8")))
                self.assertEqual(write.call_count, 2)
            self.now = began + timedelta(days=5)

    def test_two_computers_whose_watchers_cannot_start_write_nothing_for_hours_while_nothing_changes(self) -> None:
        began = self.now
        with mock.patch.object(vault_files, "write_note", wraps=vault_files.write_note) as write:
            for hours in range(13):  # until the next run is due, which the note says too
                self.now = began + hours * timedelta(hours=1, minutes=1)
                self.start("watch", hosts="no gaps")
                self.watcher_elsewhere(hosts="no gaps")
        self.assertEqual(write.call_count, 2)

    def test_the_same_mistake_that_comes_back_the_same_day_is_written_in_the_note_again(self) -> None:
        for _ in range(2):
            self.start("watch", hosts="no gaps")
            self.assertIn(status.NO_START, self.note.read_text(encoding="utf-8"))
            self.save("hosts", (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8"))
            self.assertNotIn(status.NO_START, self.look())  # a watcher at work, as the list is right

    def test_a_line_that_was_taken_out_of_the_note_or_a_note_that_is_not_true_any_more_is_written_within_the_hour(
        self,
    ) -> None:
        self.start("watch", hosts="no gaps")
        said = self.note.read_text(encoding="utf-8")
        for spoilt in (re.sub(rf"(?m)^- \*\*{status.NO_START}.*\n", "", said), f"- **Disk:** it is full\n{said}"):
            with self.subTest(spoilt[:20]):
                files.write_text(self.note, spoilt)
                for minutes, there in ((59, spoilt), (2, None)):
                    self.now += timedelta(minutes=minutes)
                    self.start("watch", hosts="no gaps")
                    note = self.note.read_text(encoding="utf-8")
                    self.assertEqual(note == spoilt, there == spoilt)
                self.assertIn(status.NO_START, note)
                self.assertNotIn("it is full", note)

    def test_a_note_is_not_written_each_minute_while_its_memory_cannot_be_opened(self) -> None:
        self.start("watch", hosts="no gaps")
        real = saved_files.load_state

        def closed(name: str, *rest: Any) -> Any:
            if name == "status.json":
                raise PermissionError(errno.EACCES, "no", name)
            return real(name, *rest)

        with (
            mock.patch.object(saved_files, "load_state", side_effect=closed),
            mock.patch.object(vault_files, "write_note", wraps=vault_files.write_note) as write,
        ):
            for _ in range(9):
                self.now += timedelta(minutes=1)
                self.start("watch", hosts="no gaps")
        self.assertLessEqual(write.call_count, 1)

    def test_a_stop_of_a_computer_whose_clock_is_hours_ahead_or_behind_stays(self) -> None:
        began = self.now
        for hours in (-7, 7):
            with self.subTest(hours):
                self.now = began + timedelta(hours=hours)
                self.watcher_elsewhere(hosts="no gaps")
                with mock.patch.object(saved_files, "STATE", self.root / "another"):
                    self.start("run", hosts="no gaps")
                self.now = began
                self.save("hosts", (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8"))
                note = self.look()
                for label in (status.NO_START, status.LAST_ATTEMPT):
                    self.assertIn(f"- **{label}:**", note)
                self.assertIn(status.LAST_ATTEMPT, self.needed())
                (self.root / "another" / "status.json").unlink()

    def test_a_stop_of_this_computer_stays_until_a_run_here_ends_well(self) -> None:
        why = f"evidence_file in config.toml names {self.cfg['evidence_file']}, and there's no file there."
        status.write_status(self.cfg, f"{self.now:{status.WRITTEN}}", problem=why)
        self.now += timedelta(days=9)
        self.assertIn(status.LAST_ATTEMPT, self.look())
        self.assertIn(status.LAST_ATTEMPT, self.needed())

    def test_a_list_that_is_half_mended_is_written_in_the_note_again(self) -> None:
        for why in ("no gaps", "no feeds"):
            self.save("hosts")
            self.start("watch", hosts=why)
            self.assertIn(why, status.as_said(self.note.read_text(encoding="utf-8")))

    def test_a_note_that_could_not_be_written_is_tried_again(self) -> None:
        away = roles.VaultAwayError("Your vault is not there", "The vault is away", "Look for its drive")
        with mock.patch.object(roles, "board_can_be_written", side_effect=away):
            self.start("watch", hosts="no gaps")
        self.start("watch", hosts="no gaps")
        self.assertIn(status.NO_START, self.note.read_text(encoding="utf-8"))

    def test_a_stop_of_this_computer_is_let_go_after_a_week_when_its_code_was_lost(self) -> None:
        self.now = datetime.now()
        self.start("run", hosts="no gaps")
        self.save("hosts", (files.SHIPPED / "data" / "hosts.toml").read_text(encoding="utf-8"))
        (self.saved / "status.json").unlink()
        for after, needed in ((timedelta(), 1), (timedelta(days=6), 1), (timedelta(days=7, minutes=2), 0)):
            self.now += after
            status.write_status(self.cfg, f"{self.now:{status.WRITTEN}}", 2)
            self.assertEqual(self.needed(), [status.LAST_ATTEMPT] * needed)
            self.now -= after
        self.assertNotIn(status.LAST_ATTEMPT, self.note.read_text(encoding="utf-8"))
        status.write_status(self.cfg, f"{self.now:{status.WRITTEN}}", problem="Claude is signed out.")
        self.now += timedelta(days=8)
        self.assertIn(status.LAST_ATTEMPT, self.needed())  # one without a code is over with the next run alone

    def test_the_code_is_kept_while_its_file_cannot_be_opened(self) -> None:
        code, there = status.this_computer(), self.saved / "status.json"
        with mock.patch.object(saved_files, "load_state", side_effect=PermissionError(errno.EACCES, "no", str(there))):
            status.keep_own(watcher="2026-12-24 16:50")
            self.assertEqual(status.this_computer(), "")
        self.assertEqual(status.this_computer(), code)

    def test_a_code_is_read_in_the_one_form_it_is_written_in_and_nothing_of_another_stays(self) -> None:
        said = "2026-12-24 18:00, stopped: hosts.toml has 50% of it."
        for end, code in (
            (" %%computer 1f3a9c%%", "1f3a9c"),
            ("%%  computer 1f3a9c  %%  ", "1f3a9c"),
            (r" %\%computer 1f3a9c%\%", "1f3a9c"),  # as 5.17.5 writes it back
            (r" %\%computer 1f3a9c%\% %%computer 0a0b0c%%", "0a0b0c"),
            (" %%computer 1f3a9%%", ""),
            (" %%computer 1f3a9c", ""),
            (" %%computer%%", ""),
            (" %%computer 1f3a9c%% and more", ""),
            (" %%computer ../../x%%", ""),
            ("", ""),
        ):
            with self.subTest(end):
                files.write_text(self.note, f"- **{status.LAST_ATTEMPT}:** {status.in_markdown(said)}{end}\n")
                lines = status.status_lines(self.note)
                self.assertEqual((lines[status.LAST_ATTEMPT], lines[status.whose(status.LAST_ATTEMPT)]), (said, code))
                status.write_watcher_status(self.cfg, "2026-12-24 18:05", [])
                [line] = re.findall(rf"(?m)^- \*\*{status.LAST_ATTEMPT}:.*$", self.note.read_text(encoding="utf-8"))
                self.assertTrue(line.endswith(f"it. %%computer {code}%%" if code else "it."), line)

    def test_a_stop_for_your_evidence_or_a_prompt_is_of_its_computer_too_and_over_with_its_next_run(self) -> None:
        for why in (
            f"evidence_file in config.toml names {self.cfg['evidence_file']}, and there's no file there.",
            f"{ui.short(self.mine / 'prompts' / 'review.md')} should start with front matter between +++ lines.",
            "prompts/review.md uses {{nmae}}, which is missing from [placeholders]",
            r"~\AppData\Roaming\rolecrawl\prompts\review.md should start with front matter between +++ lines.",
        ):
            with self.subTest(why):
                when = f"{self.now:{status.WRITTEN}}"
                with mock.patch.object(saved_files, "STATE", self.root / "another"):
                    status.write_status(self.cfg, when, problem=why)
                    self.assertEqual(self.needed(), [status.LAST_ATTEMPT])  # no look here can tell that it is right
                status.write_status(self.cfg, when, 2)
                self.assertEqual(self.needed(), [status.LAST_ATTEMPT])
                with mock.patch.object(saved_files, "STATE", self.root / "another"):
                    status.write_status(self.cfg, when, 2)
                self.assertEqual(self.needed(), [])

    def test_only_a_stop_for_files_of_its_own_says_which_computer_it_was(self) -> None:
        for why in ("Claude is signed out.", f"{files.DISK_FULL}", "50%% of it."):
            status.write_status(self.cfg, "2026-12-24 18:00", problem=why)
            self.assertEqual(status.status_lines(self.note)[status.whose(status.LAST_ATTEMPT)], "")
            self.assertNotIn(" %%", self.note.read_text(encoding="utf-8"))
        self.assertNotIn(status.COMPUTER, status.own_words())

    def test_a_stop_that_an_earlier_version_wrote_is_read_as_before(self) -> None:
        self.now = datetime.now()
        said = f"{self.now:{status.WRITTEN}}, stopped: {self.mine / 'data' / 'hosts.toml'} is wrong."
        files.write_text(
            self.note, f"- **{status.LAST_RUN}:** none has finished yet\n- **{status.LAST_ATTEMPT}:** {said}\n"
        )
        self.assertEqual(self.needed(), [status.LAST_ATTEMPT])
        status.keep_own(attempt=said)
        self.assertEqual(self.needed(), [])
        status.write_status(self.cfg, "2026-12-24 18:04", 2)
        self.assertNotIn(status.LAST_ATTEMPT, self.note.read_text(encoding="utf-8"))

    def test_a_damaged_word_of_what_was_written_here_calls_nothing_over_and_is_written_again(self) -> None:
        self.now = datetime.now()
        for damaged in ("{", "[1]", "null", "3"):
            files.write_text(self.saved / "status.json", damaged)
            self.lines[status.LAST_ATTEMPT] = (
                f"2026-12-24 18:00, stopped: {self.mine / 'data' / 'hosts.toml'} is wrong."
            )
            self.assertIn(status.LAST_ATTEMPT, [p.label for p in self.standing().problems], damaged)
            status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
            self.assertEqual(saved_files.load_state("status.json", {}), {"watcher": "2026-12-24 16:50"})

    def test_the_other_messages_that_are_read_once_are_remembered_beside_it(self) -> None:
        one_day = self.cfg | {"run_days": ["Mon"]}
        self.start("watch", tools="no tools")
        with mock.patch("sys.stderr.isatty", return_value=True, create=True), mock.patch("rolecrawl.ui.warn") as said:
            settings_file.say_one_day(one_day)
            self.assertEqual(self.remembered().keys(), {"tools"})
            (self.mine / "data" / "tools.toml").unlink()
            status.write_watcher_status(self.cfg, "2026-12-24 16:50", [])
            self.assertEqual(self.remembered(), {})
            settings_file.say_one_day(one_day)
        said.assert_called_once()

    def test_at_a_terminal_it_is_only_shown(self) -> None:
        before = self.note.read_text(encoding="utf-8")
        for command in ("run", "watch"):
            self.start(command, True, hosts="no gaps")
        self.assertEqual((self.told(), self.heartbeat.call_count, self.remembered()), (0, 0, {}))
        self.assertEqual(self.note.read_text(encoding="utf-8"), before)

    def test_systemd_says_it_until_an_alert_has_reached_you(self) -> None:
        word, came = self.root / "told", []
        with mock.patch.dict(os.environ, {"ROLECRAWL_TOLD": str(word)}):
            for start in range(1, 8):
                word.unlink(missing_ok=True)
                self.alert.return_value = start > 3
                self.start("run", hosts="a mistake")
                came.append((self.told(), word.exists()))
            self.assertEqual(came, [(1, False)] * 3 + [(1, True)] + [(0, True)] * 3)
            word.unlink()
            self.alert.return_value = False
            self.start("run", hosts="a mistake", places="another")  # which nobody has heard of yet
            self.assertFalse(word.exists())

    def test_where_it_cannot_be_remembered_no_alert_is_sent_and_the_rest_is_still_said(self) -> None:
        with mock.patch.object(saved_files, "save_state", side_effect=OSError(28, "No space left on device")):
            for command in ("run", "watch"):
                self.start(command, hosts="no gaps")
        self.assertEqual((self.told(), self.heartbeat.call_count), (0, 1))
        self.assertIn("- **Your copy of data/hosts.toml:** ", self.note.read_text(encoding="utf-8"))

    def test_a_damaged_memory_stops_neither_the_alert_nor_the_note_nor_status(self) -> None:
        for damaged in ("{", "[]", '{"lists": []}', '{"lists": {"hosts": 3}}', '{"lists": {"hosts": ["x"]}}'):
            files.write_text(self.saved / "notices.json", damaged)
            for command in ("run", "watch"):
                self.note.write_text("", encoding="utf-8")
                (self.saved / "status.json").unlink(missing_ok=True)  # or the watcher would leave the note for a day
                self.start(command, hosts="no gaps")
                self.assertIn("- **Your copy of data/hosts.toml:** ", self.note.read_text(encoding="utf-8"), damaged)
            self.assertEqual(self.told(), 1, damaged)  # by the first of them, as it is remembered again
