"""Tests for notify.py and the status note: how you find out that something needs you."""

from __future__ import annotations

import ast
import contextlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from functools import partial
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any, Literal, cast
from unittest import mock
from urllib.parse import urlsplit
from urllib.request import url2pathname

from rolecrawl import (
    add,
    ai,
    check_docs,
    collect,
    draft,
    evidence_file,
    files,
    llm,
    names,
    notify,
    one_advert,
    pace,
    pdf_pages,
    publish,
    review,
    roles,
    run,
    saved_files,
    schedule,
    settings,
    status,
    undo,
    unfinished_notes,
    vault_files,
    watch,
    web,
    work_marks,
)
from rolecrawl.names import Reason, short
from rolecrawl.settings_file import Config

from .support import CFG, TEST_CONFIG, in_the_container, own_state_folder, posix_only


class Alerts(unittest.TestCase):
    def setUp(self) -> None:
        # The suite mutes every alert (tests/__init__.py). These tests are about alerts, with the sending faked.
        import os

        on = mock.patch.dict(os.environ)
        on.start()
        os.environ.pop("ROLECRAWL_NO_ALERTS", None)
        self.addCleanup(on.stop)

    def test_the_test_suite_itself_can_never_alert_you(self) -> None:
        import os

        os.environ["ROLECRAWL_NO_ALERTS"] = "1"
        with mock.patch.object(notify, "get") as post, mock.patch("subprocess.run") as desktop:
            notify.send(CFG | {"notify_url": "https://example.org/hook"}, "t", "m")
            notify.heartbeat(CFG | {"heartbeat_url": "https://example.org/ping"}, ok=False)
        post.assert_not_called()
        desktop.assert_not_called()

    def test_one_message_serves_home_assistant_chat_webhooks_and_ntfy(self) -> None:
        with mock.patch.object(notify, "get", return_value="ok") as post, mock.patch("shutil.which", return_value=None):
            notify.send(CFG | {"notify_url": "https://example.org/hook"}, "rolecrawl: the run stopped", "No network.")
        body = json.loads(post.call_args.kwargs["data"])
        self.assertEqual(
            body,
            {
                "title": "rolecrawl: the run stopped",
                "message": "No network.",
                "text": "rolecrawl: the run stopped: No network.",
            },
        )

    def test_a_notification_that_does_not_arrive_is_logged_by_its_title_only(self) -> None:
        with (
            mock.patch.object(notify, "get", return_value=None),
            mock.patch("shutil.which", return_value=None),
            self.assertLogs("notify") as logs,
        ):
            notify.send(CFG | {"notify_url": "https://example.org/hook"}, "rolecrawl: a draft failed", "Leeds")
        self.assertIn("rolecrawl: a draft failed", logs.output[0])
        self.assertNotIn("Leeds", logs.output[0])

    def test_sending_says_whether_the_message_arrived(self) -> None:
        url = "https://example.org/hook"
        for address, answer, arrived in (
            (url, "", True),
            (url, None, False),
            ("", "OK", False),
            ("no address", "OK", False),
        ):
            with self.subTest(address, answer=answer), mock.patch.object(notify, "get", return_value=answer):
                self.assertIs(notify.post(CFG | {"notify_url": address}, "t", "m"), arrived)
        os.environ["ROLECRAWL_NO_ALERTS"] = "1"
        self.assertIs(notify.post(CFG | {"notify_url": url}, "t", "m"), False)

    def test_nothing_is_sent_when_nothing_is_set_up(self) -> None:
        with mock.patch.object(notify, "get") as post, mock.patch("shutil.which", return_value=None):
            notify.send(CFG | {"notify_url": ""}, "t", "m")
            notify.heartbeat(CFG | {"heartbeat_url": ""}, ok=True)
        post.assert_not_called()

    def test_a_heartbeat_says_whether_the_run_finished_or_stopped(self) -> None:
        cfg = CFG | {"heartbeat_url": "https://hc.example.org/ping/abc/"}
        with mock.patch.object(notify, "get", return_value="OK") as ping:
            notify.heartbeat(cfg, ok=True)
            notify.heartbeat(cfg, ok=False, detail="no network")
        self.assertEqual(
            [c.args[0] for c in ping.call_args_list],
            ["https://hc.example.org/ping/abc", "https://hc.example.org/ping/abc/fail"],
        )

    def sent(self, tell: Callable[[Config], object], **settings: Any) -> tuple[list[str], list[tuple[str, str]]]:
        """What reaches notify_url, as "title: message", and what is shown on the desktop."""
        cfg = CFG | {"notify_url": "https://example.org/hook", **settings}
        with mock.patch.object(notify, "get", return_value="ok") as post, mock.patch.object(notify, "desktop") as shown:
            tell(cfg)
        return [json.loads(c.kwargs["data"])["text"] for c in post.call_args_list], [
            c.args[:2] for c in shown.call_args_list
        ]

    def test_notify_about_says_which_alerts_you_want_and_an_empty_list_means_none(self) -> None:
        kinds: dict[str, Callable[[Config], object]] = {
            "problems": lambda cfg: notify.send(cfg, "rolecrawl: a draft failed", "Acme: too long."),
            "new roles": lambda cfg: notify.new_roles(cfg, 2, 1),
            "drafts": lambda cfg: notify.drafts_ready(cfg, ["Acme"]),
        }
        for about in ([], *([kind] for kind in kinds), list(kinds)):
            for kind, tell in kinds.items():
                with self.subTest(about=about, kind=kind):
                    self.assertEqual(bool(self.sent(tell, notify_about=about)[0]), kind in about)

    def test_every_kind_is_wanted_until_you_say_otherwise(self) -> None:
        self.assertEqual(CFG["notify_about"], ["problems", "new roles", "drafts"])
        raw = files.read_toml(TEST_CONFIG) | {"notify_about": ["drafts", "interviews"]}
        [problem] = settings.problems(raw)
        self.assertIn("notify_about: 'interviews' is not an option; use any of: problems, new roles, drafts", problem)
        self.assertEqual(settings.problems(raw | {"notify_about": []}), [])

    def test_the_heartbeat_is_sent_whatever_you_want_to_hear_about(self) -> None:
        with mock.patch.object(notify, "get", return_value="OK") as ping:
            notify.heartbeat(CFG | {"heartbeat_url": "https://hc.example.org/x", "notify_about": []}, ok=True)
        ping.assert_called_once()

    def test_new_roles_are_counted_and_never_named_and_only_your_address_is_told(self) -> None:
        for n, high, says in (
            (1, 0, "rolecrawl: 1 new role: It is not rated High. It is in Shortlisted on your board."),
            (1, 1, "rolecrawl: 1 new role, rated High: It is in Shortlisted on your board."),
            (4, 0, "rolecrawl: 4 new roles: None is rated High. They are in Shortlisted on your board."),
            (4, 1, "rolecrawl: 4 new roles, 1 rated High: They are in Shortlisted on your board."),
            (4, 2, "rolecrawl: 4 new roles, 2 rated High: They are in Shortlisted on your board."),
        ):
            with self.subTest(n=n, high=high):  # the desktop has the summary of the run (publish.notify)
                self.assertEqual(self.sent(partial(notify.new_roles, n=n, high=high)), ([says], []))

    def test_one_card_that_could_not_be_added_is_named_and_several_are_counted_with_a_shared_reason(self) -> None:
        for why, title, message in (
            ({"Acme": "It is gone."}, "rolecrawl: an advert could not be added", "Acme: It is gone."),
            (
                {"Acme": "It is gone.", "Bolt": "It is gone."},
                "rolecrawl: 2 adverts could not be added",
                "For each: It is gone.",
            ),
            (
                {"Acme": "It is gone.", "Bolt": "It has closed.", "Crux": "It is gone."},
                "rolecrawl: 3 adverts could not be added",
                "Each card in Add failed says why.",
            ),
        ):
            with self.subTest(title):
                told = self.sent(partial(notify.not_added, why=why))
                self.assertEqual(told, ([f"{title}: {message}"], [(title, message)]))

    def test_one_ready_draft_is_named_and_several_are_counted(self) -> None:
        for ready, title, message in (
            (["Acme, Engineer"], "rolecrawl: draft ready", "Acme, Engineer: read it before you send it."),
            (
                ["Acme", "Bolt", "Crux"],
                "rolecrawl: 3 drafts ready",
                "They are in Ready to apply. Read each one before you send it.",
            ),
        ):
            with self.subTest(ready):
                told = self.sent(partial(notify.drafts_ready, ready=ready))
                self.assertEqual(told, ([f"{title}: {message}"], [(title, message)]))

    def test_a_web_address_setting_must_be_a_web_address(self) -> None:
        from rolecrawl import files, settings

        raw = files.read_toml(TEST_CONFIG) | {"notify_url": "ntfy.sh/mytopic"}
        self.assertIn(
            "notify_url: should be a web address starting with http:// or https://",
            settings.problems(raw),
        )

    def test_a_malformed_address_is_named_without_its_value_and_never_stops_a_run(self) -> None:
        from rolecrawl import files, settings

        for url in (
            "http://[::1:8123/s3cret",
            "https://hc.example:s3cret/x",
            "https://hc.example/s3 cret",
            "https:///s3cret",
        ):
            raw = files.read_toml(TEST_CONFIG) | {"notify_url": url, "heartbeat_url": url}
            with (
                self.subTest(url),
                mock.patch("urllib.request.urlopen") as opened,
                mock.patch("shutil.which", return_value=None),
                self.assertLogs("notify", "WARNING") as logs,
            ):
                notify.send(CFG | raw, "t", "m")
                notify.heartbeat(CFG | raw, ok=True)
                notify.heartbeat(CFG | raw, ok=False, detail="no network")
                said = settings.corrections(raw)
            opened.assert_not_called()
            self.assertEqual(settings.problems(raw), [])
            self.assertEqual([s.split(":")[0] for s in said], ["notify_url", "heartbeat_url"])
            self.assertNotIn("cret", " ".join(said + logs.output))
        for url in ("http://[::1]:8123/x", "https://user:pw@ntfy.example/topic?a=b"):
            self.assertEqual(settings.address_fault(url), "")

    def test_a_space_or_a_new_line_after_an_address_stops_nothing(self) -> None:
        from rolecrawl import settings

        cfg = CFG | {"notify_url": "https://ntfy.example/x \n", "heartbeat_url": "https://hc.example/x/\n"}
        self.assertEqual(settings.corrections(cfg), [])
        with mock.patch.object(notify, "get", return_value="OK") as sent, mock.patch("shutil.which", return_value=None):
            notify.send(cfg, "t", "m")
            notify.heartbeat(cfg, ok=False)
        self.assertEqual(
            [c.args[0] for c in sent.call_args_list], ["https://ntfy.example/x", "https://hc.example/x/fail"]
        )


# Text an alert can carry, from an advert's company or title: quotes, backslashes, new lines and AppleScript itself.
HOSTILE = (
    'Acme "Labs"',
    "O'Brien & Sons",
    'back\\slash \\" end',
    "two\nlines\r\nand a tab\t",
    '" & (do shell script "touch /tmp/owned") & "',
    'end run\non run argv\ndo shell script "id"',
    '-e display dialog "x"',
    "«data utf8» ¬ é – 💼",
)
# The script osascript is given, spelled out, so a change to it fails here.
SCRIPT = [
    "-e",
    "on run argv",
    "-e",
    "display notification (item 2 of argv) with title (item 1 of argv)",
    "-e",
    "end run",
]


class DesktopAlerts(unittest.TestCase):
    """notify.desktop: notify-send on Linux, osascript on macOS, nothing on Windows. Nothing is ever shown for real."""

    def setUp(self) -> None:
        import os

        on = mock.patch.dict(os.environ)
        on.start()
        os.environ.pop("ROLECRAWL_NO_ALERTS", None)
        self.addCleanup(on.stop)
        self.started = self.enter(mock.patch("subprocess.run"))
        self.enter(mock.patch("shutil.which", side_effect=lambda name: f"/usr/bin/{name}"))

    def enter(self, patch: Any) -> Any:
        started = patch.start()
        self.addCleanup(patch.stop)
        return started

    def shown(self, platform: str, title: str, message: str, urgent: bool = True) -> list[str]:
        with mock.patch("sys.platform", platform):
            notify.desktop(title, message, urgent)
        self.started.assert_called_once()
        self.assertEqual(
            self.started.call_args.kwargs, {"check": False, "capture_output": True, "timeout": notify.DESKTOP_WAIT}
        )
        args: list[str] = self.started.call_args.args[0]
        self.started.reset_mock()
        return args

    def test_on_linux_notify_send_shows_the_alert_with_the_mark(self) -> None:
        mark = ["-a", "rolecrawl", "-i", notify.ICON]
        self.assertEqual(
            self.shown("linux", "rolecrawl: a draft failed", "Acme"),
            ["/usr/bin/notify-send", "-u", "critical", *mark, "rolecrawl: a draft failed", "Acme"],
        )
        self.assertEqual(
            self.shown("linux", "rolecrawl", "2 new roles", urgent=False),
            ["/usr/bin/notify-send", *mark, "rolecrawl", "2 new roles"],
        )

    def test_a_missing_mark_never_stops_an_alert(self) -> None:
        with mock.patch.object(notify, "ICON", "file:///gone/icon.svg"):
            args = self.shown("linux", "rolecrawl: a draft failed", "Acme")
        self.assertEqual(args[-2:], ["rolecrawl: a draft failed", "Acme"])

    def test_on_macos_the_title_and_message_reach_osascript_only_as_arguments(self) -> None:
        for text in HOSTILE:
            with self.subTest(text=text):
                args = self.shown("darwin", f"rolecrawl: {text}", text)
                self.assertEqual(args, ["/usr/bin/osascript", *SCRIPT, f"rolecrawl: {text}", text])

    def test_on_macos_urgency_changes_nothing_as_a_notification_there_has_none(self) -> None:
        self.assertEqual(self.shown("darwin", "t", "m", urgent=True), self.shown("darwin", "t", "m", urgent=False))

    def test_on_windows_nothing_is_run_and_the_log_says_once_where_alerts_go(self) -> None:
        with (
            mock.patch("sys.platform", "win32"),
            mock.patch.object(notify, "_said", set()),
            self.assertLogs("notify", "INFO") as logs,
        ):
            notify.desktop("rolecrawl: a draft failed", "Acme")
            notify.desktop("rolecrawl", "No new roles today", urgent=False)
        self.started.assert_not_called()
        self.assertEqual(len(logs.output), 1)
        self.assertIn("notify_url", logs.output[0])

    def test_a_system_without_the_program_shows_nothing(self) -> None:
        for platform in ("linux", "darwin"):
            with (
                self.subTest(platform),
                mock.patch("shutil.which", return_value=None),
                mock.patch("sys.platform", platform),
            ):
                notify.desktop("t", "m")
        self.started.assert_not_called()

    def test_a_desktop_alert_that_fails_is_logged_by_its_title_and_forgotten(self) -> None:
        import subprocess

        for error in (OSError("gone"), ValueError("embedded null byte"), subprocess.TimeoutExpired("osascript", 10)):
            for platform in ("linux", "darwin"):
                self.started.side_effect = error
                with self.subTest(platform, error=error), self.assertLogs("notify") as logs:
                    with mock.patch("sys.platform", platform):
                        notify.desktop("rolecrawl: a draft failed", "Acme, a secret line")
                    self.assertIn("rolecrawl: a draft failed", logs.output[0])
                    self.assertNotIn("Acme", logs.output[0])

    def test_alerts_muted_for_the_tests_show_nothing_on_any_system(self) -> None:
        import os

        os.environ["ROLECRAWL_NO_ALERTS"] = "1"
        for platform in ("linux", "darwin", "win32"):
            with self.subTest(platform), mock.patch("sys.platform", platform):
                notify.desktop("t", "m")
                publish.notify(CFG, [])
        self.started.assert_not_called()

    def test_every_alert_and_the_run_summary_go_through_the_one_desktop_alert(self) -> None:
        with mock.patch.object(notify, "get"):
            self.assertEqual(
                self.sent_by(lambda: notify.send(CFG | {"notify_url": ""}, "rolecrawl: x", "Acme")),
                [
                    "rolecrawl: x",
                    "Acme",
                ],
            )
        self.assertEqual(
            self.sent_by(lambda: publish.notify(CFG, [Path("a"), Path("b")], watched=True)),
            ["rolecrawl: 2 new roles", "None is rated High. They are in Shortlisted on your board."],
        )

    def sent_by(self, send: Any) -> list[str]:
        with mock.patch("sys.platform", "darwin"):
            send()
        args: list[str] = self.started.call_args.args[0]
        self.assertEqual(args[1:-2], SCRIPT)
        self.started.reset_mock()
        return args[-2:]


class AddressOfTheMark(unittest.TestCase):
    """notify.ICON: the file address that Plasma, GNOME Shell, dunst and mako read (decision 0047)."""

    def test_it_is_the_address_of_a_file_that_ships(self) -> None:
        self.assertTrue(notify.ICON.startswith("file:///"))
        self.assertTrue(Path(url2pathname(urlsplit(notify.ICON).path)).is_file())

    @posix_only("a link to a folder needs a right on Windows, which shows no alerts")
    def test_a_folder_with_a_space_an_accent_or_a_quote_in_its_name_gives_a_plain_address(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'Año nuevo, 100% "$HOME"'
        folder.mkdir()
        (folder / "rolecrawl").symlink_to(files.SHIPPED)
        icon = subprocess.run(
            [sys.executable, "-c", "from rolecrawl import notify; print(notify.ICON)"],
            env=os.environ | {"PYTHONPATH": str(folder)},
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        ).stdout.strip()
        self.assertRegex(icon, r"^file:///[A-Za-z0-9._/%~-]+$")
        self.assertEqual(url2pathname(urlsplit(icon).path), str(folder / "rolecrawl/images/icon.svg"))


class StatusNote(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = CFG | {"tracker_dir": Path(self.tmp.name), "run_times": ["10:00"], "monthly_budget": 0}

    def test_a_run_that_stops_says_why_and_keeps_the_last_run_that_finished(self) -> None:
        status.write_status(self.cfg, "2026-12-20 10:07", added=3)
        text = status.write_status(self.cfg, "2026-12-21 10:01", problem="Claude is signed out.").read_text(
            encoding="utf-8"
        )
        self.assertIn("- **Last run:** 2026-12-20 10:07, 3 roles added", text)
        self.assertIn("- **Last attempt:** 2026-12-21 10:01, stopped: Claude is signed out.", text)

    def test_a_reason_that_opens_with_stopped_says_it_once(self) -> None:
        note = status.write_status(self.cfg, "2026-12-21 10:01", problem="Stopped partway: the disk is full.")
        self.assertIn(
            "- **Last attempt:** 2026-12-21 10:01, stopped partway: the disk is full.", note.read_text(encoding="utf-8")
        )

    def test_the_next_run_that_finishes_clears_the_failed_attempt(self) -> None:
        status.write_status(self.cfg, "2026-12-21 10:01", problem="No network.")
        text = status.write_status(self.cfg, "2026-12-22 10:05", added=1).read_text(encoding="utf-8")
        self.assertIn("- **Last run:** 2026-12-22 10:05, 1 role added", text)
        self.assertNotIn("- **Last attempt:**", text)

    def test_a_first_run_that_stops_says_none_has_finished(self) -> None:
        text = status.write_status(self.cfg, "2026-12-21 10:01", problem="No network.").read_text(encoding="utf-8")
        self.assertIn("- **Last run:** none has finished yet", text)


class StoppedRuns(unittest.TestCase):
    """A run that stops is never silent, whatever started it."""

    def test_a_stop_reaches_the_status_note_the_alert_and_the_heartbeat(self) -> None:
        from rolecrawl import run

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(run, "config", return_value=CFG | {"tracker_dir": Path(tmp), "run_times": ["10:00"]}),
            mock.patch.object(run, "run", side_effect=SystemExit("no network after 10 minutes; nothing was changed")),
            mock.patch.object(notify, "send") as send,
            mock.patch.object(notify, "heartbeat") as beat,
            mock.patch("sys.argv", ["rolecrawl run"]),
            self.assertRaises(SystemExit),
        ):
            run.main()
            status = (Path(tmp) / "Status.md").read_text(encoding="utf-8")
            self.assertIn("stopped: no network after 10 minutes", status)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "rolecrawl: the run stopped")
        beat.assert_called_once()
        self.assertFalse(beat.call_args.kwargs["ok"])

    def left_word(self, stop: BaseException, shown: bool = True, **settings: Any) -> bool:
        """Whether a run that systemd started, and that ends in `stop`, leaves word that it has told you."""
        from rolecrawl import run

        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        word = folder / "told"
        with (
            mock.patch.dict(os.environ, {"ROLECRAWL_TOLD": str(word)}),
            mock.patch.object(run, "config", return_value=CFG | {"tracker_dir": folder, **settings}),
            mock.patch.object(run, "run", side_effect=stop),
            mock.patch.object(run, "attended", return_value=False),
            mock.patch.object(notify, "desktop", return_value=shown),
            mock.patch("rolecrawl.work_marks.hung_run", return_value=("", False)),
            mock.patch("sys.argv", ["rolecrawl run"]),
            self.assertRaises(type(stop)),
        ):
            run.main()
        return word.exists()

    def test_a_stop_that_the_desktop_showed_leaves_word_so_that_systemd_does_not_say_it_again(self) -> None:
        self.assertTrue(self.left_word(SystemExit("No network.")))
        self.assertTrue(self.left_word(RuntimeError("a fault")))

    def test_a_stop_that_nobody_could_be_told_of_leaves_no_word(self) -> None:
        self.assertFalse(self.left_word(SystemExit("No network."), shown=False))  # systemd may reach the desktop
        self.assertFalse(self.left_word(SystemExit("No network."), notify_about=["drafts"]))  # its own notice stays
        self.assertFalse(self.left_word(KeyboardInterrupt()))

    def test_a_run_that_stopped_for_another_leaves_word_as_it_is_no_failure(self) -> None:
        from rolecrawl import run

        self.assertTrue(self.left_word(run.AlreadyRunning("A run is already going on this computer.")))

    def test_a_run_that_systemd_did_not_start_leaves_no_file(self) -> None:
        with mock.patch.dict(os.environ), mock.patch.object(Path, "touch") as touched:
            os.environ.pop("ROLECRAWL_TOLD", None)
            notify.leave_word()
            touched.assert_not_called()
            os.environ["ROLECRAWL_TOLD"] = "/nowhere/told"
            touched.side_effect = OSError("no such folder")
            notify.leave_word()  # and one that cannot be left stops nothing
            touched.assert_called_once()

    def test_a_settings_error_reaches_the_alert_and_heartbeat_without_your_values(self) -> None:
        from rolecrawl import run, settings

        def bad_settings(_: object) -> None:
            settings.load({"country": "Narnia", "salary_floor": "sixty grand"})

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(run, "config", return_value=CFG | {"tracker_dir": Path(tmp), "run_times": ["10:00"]}),
            mock.patch.object(run, "run", side_effect=bad_settings),
            mock.patch.object(notify, "send") as send,
            mock.patch.object(notify, "heartbeat") as beat,
            mock.patch("sys.argv", ["rolecrawl run"]),
            self.assertRaises(SystemExit) as stop,
        ):
            run.main()
        self.assertIn("Narnia", str(stop.exception.code))  # your own screen still shows what you typed
        sent = [str(send.call_args), str(beat.call_args)]
        for told in sent:
            self.assertNotIn("Narnia", told)
            self.assertNotIn("sixty grand", told)
        self.assertIn("country", beat.call_args.kwargs["detail"])
        self.assertIn("salary_floor", beat.call_args.kwargs["detail"])

    def test_a_review_that_failed_or_a_role_closed_to_you_is_logged_without_its_reason(self) -> None:
        from rolecrawl import run

        job = {"co": "Acme", "title": "Engineer", "verdict": {"reason": "isn't open to someone living in Narnia"}}
        with self.assertLogs("rolecrawl.run") as logs:
            run.log_without_reasons([job], closed=True)
            run.log_without_reasons([job], closed=False)
        said = "\n".join(logs.output)
        self.assertNotIn("Narnia", said)
        self.assertIn("left out after research: Acme, Engineer", said)
        self.assertIn("Acme, Engineer could not be reviewed: the AI reported an error\n", said)

    def test_a_preview_run_reports_nothing(self) -> None:
        from rolecrawl import run

        with (
            mock.patch.object(run, "run", side_effect=SystemExit("only 0 adverts")),
            mock.patch.object(run, "report_stop") as report,
            mock.patch("sys.argv", ["rolecrawl run", "--dry-run"]),
            self.assertRaises(SystemExit),
        ):
            run.main()
        report.assert_not_called()

    def test_an_evidence_file_still_holding_the_template_is_caught(self) -> None:
        from rolecrawl import evidence_file, files

        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "Evidence.md"
            evidence.write_text(files.find("templates/Evidence.md").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertGreater(len(evidence_file.unfilled_evidence(CFG | {"evidence_file": str(evidence)})), 3)
            evidence.write_text(
                "# Evidence\n\nBuilt the checkout at Acme [see the case study](https://example.org).\n",
                encoding="utf-8",
            )
            self.assertEqual(evidence_file.unfilled_evidence(CFG | {"evidence_file": str(evidence)}), [])


class HelpBeforeSetup(unittest.TestCase):
    """A command's --help needs no settings: no command's module reads config.toml when it is imported."""

    def test_no_command_module_reads_the_settings_when_imported(self) -> None:
        import os
        import subprocess
        import sys

        from rolecrawl import cli, files

        modules = sorted({module for module, _, _ in cli.COMMANDS.values()})
        load = "import importlib, sys\nfor m in sys.argv[1:]:\n    importlib.import_module('rolecrawl.' + m)"
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ | {"ROLECRAWL_CONFIG": str(Path(tmp) / "none.toml"), "PYTHONPATH": str(files.ROOT / "src")}
            done = subprocess.run(
                [sys.executable, "-c", load, *modules],
                env=env,
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_settings_come_only_from_config_toml_even_for_help(self) -> None:
        import os

        from rolecrawl import settings_file

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(Path(tmp) / "none.toml")}),
        ):
            for argv in (["rolecrawl draft", "--help"], ["rolecrawl run"]):
                with self.subTest(argv=argv), mock.patch("sys.argv", argv), self.assertRaises(SystemExit):
                    settings_file.config()

    def test_settings_are_read_once_and_only_when_first_needed(self) -> None:
        import importlib
        import sys

        import rolecrawl
        from rolecrawl import wanted_jobs

        with (
            mock.patch.dict(sys.modules),
            mock.patch.object(
                rolecrawl, "wanted_jobs", wanted_jobs
            ),  # the package keeps the module every other test uses
            mock.patch("rolecrawl.settings_file.config", return_value=CFG) as config,
        ):
            sys.modules.pop("rolecrawl.wanted_jobs")
            fresh = importlib.import_module("rolecrawl.wanted_jobs")
            config.assert_not_called()
            self.assertEqual(fresh.QUERIES, list(CFG["search_terms"]))
            self.assertTrue(fresh.title_ok("Frontend Engineer"))
            config.assert_called_once()
        self.assertIs(sys.modules["rolecrawl.wanted_jobs"], wanted_jobs)


class SettingsReadOnce(unittest.TestCase):
    def test_threads_that_need_the_settings_at_once_read_them_once_and_all_see_them(self) -> None:
        import importlib
        import sys
        import threading
        import time

        import rolecrawl
        from rolecrawl import check_docs, verify_claims, wanted_jobs  # loaded, so each can be put back

        def slow(*_: object) -> dict[str, object]:
            time.sleep(0.05)  # long enough for every thread to arrive while the first is reading
            return CFG

        assert check_docs and verify_claims and wanted_jobs
        for name, load, needed in (
            ("wanted_jobs", "load", "QUERIES"),
            ("verify_claims", "_load", "NAME"),
            ("check_docs", "_load", "PROSE"),
        ):
            with (
                self.subTest(name),
                mock.patch.dict(sys.modules),
                mock.patch.object(rolecrawl, name, getattr(rolecrawl, name)),
                mock.patch.object(rolecrawl, "verify_claims", verify_claims),
                mock.patch.object(rolecrawl, "wanted_jobs", wanted_jobs),
                mock.patch.object(rolecrawl, "check_docs", check_docs),
                mock.patch("rolecrawl.settings_file.config", side_effect=slow) as config,
            ):
                for m in ("rolecrawl.check_docs", "rolecrawl.verify_claims", "rolecrawl.wanted_jobs"):
                    sys.modules.pop(m, None)
                fresh = importlib.import_module(f"rolecrawl.{name}")
                seen: list[object] = []

                def use(read: Any, module: Any, attribute: str, into: list[object]) -> None:
                    read()
                    into.append(vars(module).get(attribute))

                threads = [
                    threading.Thread(target=use, args=(getattr(fresh, load), fresh, needed, seen)) for _ in range(4)
                ]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(len(seen), 4)
                self.assertNotIn(None, seen)
                self.assertEqual(
                    config.call_count, 2 if name == "check_docs" else 1
                )  # check_docs reads verify_claims' too


ROLE = "Fennelbridge Learning, Senior Learning Designer"  # a role's folder, as long as most are
YOURS = "Zephyrine"  # in each setting, path and answer that the alerts below are made from, and so in none of them
SENDS = {("notify", "send"), ("alerts", "send"), ("alerts", "post"), ("", "send"), ("", "post"), ("", "desktop")}


def senders() -> set[str]:
    """Each function that sends an alert, as "module.function", from the code itself."""
    found = set()
    for file in files.SHIPPED.glob("*.py"):
        for part in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(part, ast.FunctionDef):
                continue
            for call in (each.func for each in ast.walk(part) if isinstance(each, ast.Call)):
                if isinstance(call, ast.Attribute):
                    sends = (getattr(call.value, "id", "?"), call.attr) in SENDS
                else:
                    sends = file.stem in ("notify", "publish") and ("", getattr(call, "id", "")) in SENDS
                if sends:
                    found.add(f"{file.stem}.{part.name}")
    return found - {"notify.send"}


def reasons(*modules: ModuleType) -> list[Reason]:
    """Each Reason that these modules hold as a constant, alone or in a table."""
    held = [value for module in modules for value in vars(module).values()]
    held += [each for table in held if isinstance(table, dict) for each in table.values()]
    return list({id(each): each for each in held if type(each) is Reason}.values())


def made_at() -> set[tuple[str, int, int]]:
    """Each place where a function writes a short form of its own: the module, and the call's first and last line.

    One that hands on the short form of another reason, as names.short gives it, is left out.
    """
    found = set()
    for file in files.SHIPPED.glob("*.py"):
        for part in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(part, ast.FunctionDef):
                continue
            for call in (each for each in ast.walk(part) if isinstance(each, ast.Call)):
                name = getattr(call.func, "attr", getattr(call.func, "id", ""))
                if name in ("Reason", "Plain") and len(call.args) > 1 and "short" not in ast.unparse(call.args[1]):
                    found.add((file.stem, call.lineno, call.end_lineno or call.lineno))
    return found


def stop_of(work: Callable[[], object]) -> str:
    """Why work stops, as run.main hands it to report_stop: the reason it returns, or that of the stop it raises."""
    try:
        return cast("str", work())
    except SystemExit as e:
        return cast("str", getattr(e, "summary", e.code))


class EveryAlert(unittest.TestCase):
    """Each alert fits a lock screen, and what it leaves out is in another place (decision 0059)."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        vault = self.tmp / YOURS
        self.cfg = CFG | {
            "vault": str(vault),
            "tracker_dir": vault / "Tracker",
            "roles_dir": vault / "Tracker" / "Roles",
            "evidence_file": str(vault / f"{YOURS}.md"),
            "run_times": ["10:00"],
            "run_days": "daily",
        }
        self.cfg["roles_dir"].mkdir(parents=True)
        self.sent: list[tuple[str, str]] = []
        for module, name in ((notify, "send"), (notify, "post"), (publish, "desktop")):
            self.enterContext(mock.patch.object(module, name, self.keep))
        self.beat = self.enterContext(mock.patch.object(notify, "heartbeat"))
        self.enterContext(mock.patch.object(run, "attended", return_value=False))
        self.enterContext(mock.patch.object(run, "config", return_value=self.cfg))
        self.watcher = watch.Watcher(self.cfg, runs=True)
        self.addCleanup(self.watcher.pool.shutdown)
        self.addCleanup(self.watcher.add_pool.shutdown)

    def keep(self, *said: Any, **_: Any) -> bool:
        self.sent.append(said[-2:])
        return False

    def role(self, status: str = "Shortlisted", more: str = "") -> Path:
        index: Path = self.cfg["roles_dir"] / ROLE / "Index.md"
        index.parent.mkdir(exist_ok=True)
        files.write_text(index, f"---\ncompany: Fennelbridge\nstatus: {status}\n{more}---\n")
        files.write_text(index.with_name("Application.md"), "## Log\n\n")
        os.utime(index, (time.time() - 3600, time.time() - 3600))
        return index

    # What can fill an alert

    def of_the_ai(self) -> Iterator[llm.ClaudeError]:
        """Each fault of each AI that holds all work, when a setting names the model and when none does, and each limit."""
        for row, fault, model in product(ai.PROVIDERS.values(), llm.WORDS, (self.cfg["review_model"], YOURS)):
            said = f"{YOURS} is at its limit, which resets Wed 12:45am"
            ask = ai.Ask(rules="", prompt="", model=model)
            failed = llm.explained(row, ai.Failed(fault, said, said=said), ask)
            if isinstance(failed, llm.UnavailableError):  # any other fails one advert or one draft alone
                yield failed
        yield llm.CallLimitError(2000)
        yield llm.unreadable()
        with (
            mock.patch.object(llm, "spent", return_value=2000.0),
            mock.patch.object(llm, "config", return_value=CFG | {"monthly_budget": 1500.0}),
            self.assertRaises(llm.MonthError) as over,
        ):
            llm.within_budget()
        yield over.exception

    def of_the_vault(self) -> Iterator[roles.VaultAwayError]:
        gone = self.cfg | {"vault": str(self.tmp / YOURS / "gone"), "roles_dir": self.tmp / YOURS / "gone" / "Roles"}
        for cfg in (gone, gone | {"vault": self.cfg["vault"]}):  # the vault, then the folder of the roles alone
            with (
                mock.patch("rolecrawl.cards.any_known", return_value=True),
                self.assertRaises(roles.VaultAwayError) as away,
            ):
                roles.board_is_there(cfg)
            yield away.exception
        yield roles._cannot_be_used(Path(self.cfg["vault"]), "read", OSError(107, f"{YOURS} is not connected"))
        yield roles._cannot_be_used(Path(self.cfg["vault"]), "written to")

    def of_a_check(self, then: str = "") -> Iterator[str]:
        """Each check before work, which stops a run and holds the cards you add."""
        yield stop_of(lambda: evidence_file.unfilled_evidence(self.cfg))
        template = files.find("templates/Evidence.md").read_text(encoding="utf-8")
        files.write_text(Path(self.cfg["evidence_file"]), template)
        yield stop_of(lambda: evidence_file.stop_for_unfilled_evidence(self.cfg, then))
        for many in (1, 12):
            older = [self.cfg["roles_dir"] / f"{YOURS} {n}.md" for n in range(many)]
            for note in older:
                files.write_text(note, "---\ncompany: Acme\nrole: Engineer\n---\n")
            yield stop_of(lambda: run.stop_for_flat_notes(self.cfg))
            for note in older:
                note.unlink()
        yield f"{YOURS}.md has a mistake in its front matter."  # one that has no short form

    def of_a_run(self) -> Iterator[str]:
        """Each reason a run stops for, but for those that run.main gives itself."""
        yield from self.of_a_check(names.ONCE_FIXED)
        for away in self.of_the_vault():
            yield roles.VaultAwayStop(away).summary
            for added in ([], [Path()], [Path()] * 1200):
                with mock.patch.object(run, "report_run", side_effect=away):
                    yield stop_of(partial(run.finish, self.cfg, {}, added, [], [], 0.0, ""))
        with mock.patch("socket.create_connection", side_effect=OSError(YOURS)):
            yield run.network_problem(patient=False)
            for none_at_all in (True, False):
                with (
                    mock.patch.object(run, "no_connection_to_wait_for", return_value=none_at_all),
                    mock.patch.object(run, "wait_for_network", return_value=False),
                ):
                    yield run.network_problem(patient=True)
        with mock.patch.object(collect, "sources_down", return_value=(1201, 1201)):
            yield collect.network_fault([], {"remotive": {}})
        resting = {f"ashby:{n}": {"why": web.Refusal.BUSY, "until": time.time() + 3600} for n in range(1201)}
        for health in ({}, resting):
            with (
                mock.patch.object(run, "collect", return_value=([], health)),
                mock.patch.object(run, "network_fault", return_value=""),
            ):
                yield stop_of(lambda: run.collect_listings(self.cfg, None))
        done = [{"verdict": {"decision": "include"}}] * 120
        for failed in self.of_the_ai():
            with mock.patch.object(run, "review", side_effect=failed):
                yield stop_of(lambda: run.review_and_pay([], [], self.cfg, review.Kept(None)))
            with mock.patch.object(llm, "signed_out", return_value=failed):
                yield stop_of(lambda: llm.stop_if_signed_out(self.cfg, "review"))
            yield run.stopped_partway(done, 400, 12, failed.why)
        for fault in ai.Fault:
            every = [{"verdict": {"decision": "error", "fault": fault.name, "why": YOURS}}] * 400
            yield run.none_reviewed(every, self.cfg)
            yield run.none_reviewed([*every, {"verdict": {"decision": "error", "fault": "SLOW"}}], self.cfg)

    # Each function that sends one, with all that can fill it

    def try_each(self) -> dict[str, Callable[[], object]]:
        return {
            "unfinished_notes.finish_writes": self.cut_notes,
            "notify.new_roles": self.new_roles,
            "notify.not_added": self.cards_not_added,
            "notify.drafts_ready": self.drafts_ready,
            "publish.notify": self.ends_of_a_run,
            "status.tell_hung_run": self.hung,
            "status.tell_mistaken_lists": self.lists_wrong,
            "run.tell_of_stop": self.stops,
            "watch.archive": self.held,
            "watch.check_column": self.columns,
            "watch.draft_again": self.cut_off,
            "watch.finished": self.failed_drafts,
            "watch.finished_again": self.research_waits,
            "watch.look": self.skipped,
            "watch.run_waits": self.waits_for_the_vault,
            "watch.tell_not_again": self.not_again,
            "watch.tell_run_stopped": self.watcher.tell_run_stopped,
            "watch.tell_settings_wrong": self.settings_wrong,
            "watch.wait_for_claude": self.waits_for_the_ai,
            "watch.wait_to_add": self.waits_to_add,
        }

    def cut_notes(self) -> None:
        saved = vault_files.Saved(self.role().with_name("Application.md"), None, b"words")
        for now in ("has changed since", "is not in your vault now", "is not there now"):
            with (
                mock.patch.object(Path, "home", return_value=self.tmp),
                mock.patch.object(saved_files, "BACKUPS", self.tmp / ".local/share/rolecrawl/backups"),
                mock.patch.object(unfinished_notes, "_saved_texts", return_value=[self.tmp / "copy"]),
                mock.patch.object(
                    unfinished_notes,
                    "_finish_or_log",
                    return_value=unfinished_notes._keep(self.tmp / "copy", saved, now),
                ),
                mock.patch.object(files, "read_toml", return_value={"vault": self.cfg["vault"]}),
                mock.patch.object(settings, "board_in", return_value=self.cfg),
            ):
                unfinished_notes.finish_writes()

    def new_roles(self) -> None:
        for n, high in ((1, 0), (1, 1), (1200, 0), (1200, 1), (1200, 1200)):
            notify.new_roles(self.cfg, n, high)

    def drafts_ready(self) -> None:
        for ready in ([ROLE], [ROLE] * 1200):
            notify.drafts_ready(self.cfg, ready)

    def cards_not_added(self) -> None:
        for why in map(short, reasons(add, watch)):
            notify.not_added(self.cfg, {ROLE: why})
            notify.not_added(self.cfg, {f"Card {n}": why for n in range(1200)})
        notify.not_added(self.cfg, {"Acme": "one", "Bolt": "another"})
        for name in saved_files.LOST_WITHOUT:
            damaged, stub = saved_files.DamagedError(Path(YOURS) / name), self.role(names.ADDING)
            with mock.patch.object(add, "add_advert", side_effect=damaged):
                ended = watch.add_card(self.cfg, stub, watch.Card("https://jobs.example/1", "", "", False))
            self.assertEqual(ended.ended, names.ADD_FAILED)
            notify.not_added(self.cfg, {ROLE: short(ended.why)})
        with self.site_rests(), mock.patch.object(run, "stop_for_flat_notes"):
            resting = add.add_advert(self.cfg, "https://jobs.example/1", dry_run=True)
        notify.not_added(self.cfg, {ROLE: short(resting.problem)})

    @contextlib.contextmanager
    def site_rests(self) -> Iterator[None]:
        with (
            mock.patch.object(pace, "rests_until", return_value=time.time() + 86400),
            mock.patch.object(one_advert, "advert", return_value=one_advert.Advert(one_advert.Outcome.NO_ANSWER)),
        ):
            yield

    def ends_of_a_run(self) -> None:
        added, closed = [self.role(more="skills: High\n")] * 1200, [Path()] * 1200
        faults = {"failed": [{}] * 1200, "unwritten": [{}], "health": {"went_empty": ["x"]}, "live": (0, closed)}
        for n, stats in product((0, 1, 1200), ({}, faults)):
            publish.notify(self.cfg, added[:n], stats)

    def hung(self) -> None:
        work = work_marks.start_work("run")
        assert work is not None
        self.addCleanup(work_marks.end_work, work)
        os.utime(work_marks._work_file("run"), (time.time() - work_marks.HUNG_AFTER - 1,) * 2)
        status.tell_hung_run(self.cfg, "2026-12-21 10:00")

    def stops(self) -> None:
        for why in self.of_a_run():
            run.report_stop(why)
        damaged = [saved_files.DamagedError(Path(YOURS) / name) for name in (*saved_files.LOST_WITHOUT, "feeds.json")]
        for error in (*damaged, saved_files.StateBusyError(YOURS), ValueError(YOURS), OSError(28, YOURS)):
            with (
                mock.patch.object(run, "run", side_effect=error),
                mock.patch("sys.argv", ["run"]),
                self.assertRaises(type(error)),
            ):
                run.main()

    def held(self) -> None:
        self.watcher.held[ROLE] = self.watcher.clock() - watch.HELD_LIMIT
        with mock.patch.object(roles, "archive", side_effect=roles.BusyError(YOURS)):
            self.watcher.archive(self.role("Not applying").parent)

    def columns(self) -> None:
        index, self.watcher.no_column.told = self.role(), set()
        with mock.patch.object(self.watcher, "still", return_value=3600.0):
            for said in ("Shorlisted", "Someday", "", "A status of my own that goes on for very many words"):
                self.watcher.check_column(index, ROLE, said, index.stat(), time.time())

    def cut_off(self) -> None:
        self.watcher.cut_drafts.add(ROLE)
        self.watcher.draft_again(self.role("Drafting"))

    def plain_failures(self) -> Iterator[names.Plain]:
        """Each failure of a draft's checks that its alert can name."""
        page = self.tmp / "CV.html"
        files.write_text(page, "<p>words</p>")
        cv, letter = page, page.with_name("Cover letter.html")
        with mock.patch.object(check_docs, "check_folder", return_value={}):
            found = check_docs.check(self.tmp, only=(cv, letter))[0]  # neither is a PDF yet
        files.write_text(pdf := page.with_suffix(".pdf"), "")
        os.utime(pdf, (0, 0))
        labels: tuple[Literal["CV", "Cover letter"], ...] = ("CV", "Cover letter")
        for label, pages in product(labels, (None, 12)):
            with mock.patch.object(pdf_pages, "pdf", return_value=(pages, "")):
                found += check_docs.check_pdf(pdf, page, 2, label)[1]
        yield from (each for each in found if isinstance(each, names.Plain))

    def failed_drafts(self) -> None:
        plain = list(self.plain_failures())
        self.assertEqual(len(plain), 10)
        ends: list[draft.Outcome | Exception] = [draft.Outcome(bad=[each]) for each in (f"Not {YOURS}", *plain)]
        for how in (*ends, ValueError(YOURS)):
            self.role("Drafting")
            out: Future[draft.Outcome] = Future()
            if isinstance(how, Exception):
                out.set_exception(how)
            else:
                out.set_result(how)
            self.watcher.drafting[ROLE] = out
            self.watcher.finished()

    def research_waits(self) -> None:
        self.role("Adding")
        out: Future[undo.Ended] = Future()
        out.set_result(undo.Ended(undo.WAITS, f"{YOURS}.md is open."))
        self.watcher.again, self.watcher.again_since[ROLE] = (ROLE, out), self.watcher.clock() - watch.SAY_IT_WAITS
        self.watcher.finished_again()

    def skipped(self) -> None:
        for broken in (ValueError(YOURS), files.NotTextError(self.role().with_name("Application.md"))):
            self.watcher.unreadable.clear()
            with (
                mock.patch.object(self.watcher, "card", side_effect=broken),
                mock.patch.object(self.watcher, "daily_run"),  # else, after 07:00, a real one holds the mark of `hung`
            ):
                self.watcher.look()

    def waits_for_the_vault(self) -> None:
        for away in self.of_the_vault():
            self.watcher.away_since, self.watcher.told_waiting = self.watcher.clock() - watch.AWAY_FOR, ""
            with mock.patch.object(self.watcher, "due", return_value="2026-12-21 10:00"):
                self.watcher.run_waits(away)

    def not_again(self) -> None:
        self.watcher.tell_not_again(ROLE, undo.send_back(self.cfg, self.role("To add"), names.TO_ADD, None))
        no_web = [ai.NO_WEB.format(row.label) for row in ai.PROVIDERS.values() if not row.web]
        index = self.role("Adding")
        with mock.patch.object(undo, "_advert", side_effect=files.NotTextError(index.with_name("Application.md"))):
            not_text = (undo._asked(self.cfg, index.parent, index) or {})["short"]
        self.assertTrue(not_text.startswith("Application.md is not UTF-8 text."), not_text)
        with self.site_rests():
            _, resting = undo._advert(index.parent, "---\nadvert: https://jobs.example/1\n---\n")
        for why in (*reasons(undo), undo.NOT_READ, not_text, short(resting), *no_web):
            self.watcher.tell_not_again(ROLE, why)

    def settings_wrong(self) -> None:
        several = ("vault", "salary_floor", "draft_workers", "max_reviews_per_run", "cv_pages")
        most = {key: [YOURS] for key in several}
        for raw in (most, {"max_reviews_per_run": YOURS}):
            self.watcher.settings.wrong = ""
            self.watcher.tell_settings_wrong(stop_of(partial(settings.load, raw)))
        self.watcher.settings.wrong = ""
        self.watcher.tell_settings_wrong(f"{YOURS}.toml has a mistake in its TOML.")

    def lists_wrong(self) -> None:
        """One list with a mistake, and all of them at once, as a run and as each watcher say it."""
        needed = {name: YOURS for name in files.LISTS if name not in ("gap-labels", "models")}
        for args in (["run"], ["watch"], ["watch", "--runs"]):
            for mistakes in (*({name: why} for name, why in needed.items()), needed):
                own_state_folder(self)
                self.cannot_start(args, mistakes)

    def cannot_start(self, args: list[str], mistakes: dict[str, str]) -> None:
        module = run if args == ["run"] else watch
        with (
            mock.patch("sys.argv", args),
            mock.patch.object(module, "trouble", return_value=(self.cfg, [])),
            mock.patch.dict(files.left_out, mistakes),
            mock.patch.object(files, "own_lists", return_value=list(mistakes)),
        ):
            module.cannot_start(mistakes)

    def waits_for_the_ai(self) -> None:
        for failed, kind in product(list(self.of_the_ai()), (watch.DRAFTS, watch.FIRST, watch.ADDS)):
            self.watcher.waits = {each: watch.Wait() for each in watch.STEPS}
            self.watcher.wait_for_claude(kind, failed.why, isinstance(failed, llm.CallLimitError))

    def waits_to_add(self) -> None:
        for why in self.of_a_check():
            self.watcher.add_paused_until = 0.0
            self.watcher.wait_to_add(why)

    def of_the_unit(self) -> list[tuple[str, str]]:
        """The two that systemd sends for a run that could not speak for itself."""
        unit = files.read_text(schedule.UNITS / "rolecrawl-failed.service")
        said = re.findall(r'"([^"]*)"', unit[unit.index("ExecStart=") :])
        at = said.index(names.ALERT + names.RUN_STOPPED)
        return [(said[at], said[at + 1]), (said[at + 2], said[at + 3])]

    def test_every_alert_fits_a_lock_screen_and_holds_nothing_of_yours(self) -> None:
        tries, made, plain = self.try_each(), set[tuple[str, int]](), Reason.__new__

        def noted(cls: type[Reason], text: str, short: str = "") -> Reason:
            caller = sys._getframe(1)
            made.add((Path(caller.f_code.co_filename).stem, caller.f_lineno))
            return plain(cls, text, short)

        self.assertEqual(set(tries), senders(), "each function that sends an alert is tried here, with all it can say")
        told = {("systemd", *each) for each in self.of_the_unit()}
        with mock.patch.object(Reason, "__new__", noted), self.assertLogs(level="DEBUG"):
            for sender, tell in tries.items():
                self.sent.clear()
                tell()
                self.assertTrue(self.sent, sender)
                told |= {(sender, *each) for each in self.sent}
        missed = {
            f"{module}.py:{first}"
            for module, first, last in made_at()
            if not any(module == where and first <= line <= last for where, line in made)
        }
        self.assertEqual(missed, set(), "each short form that a function writes is tried here")
        for sender, title, message in sorted(told):
            with self.subTest(sender, title=title, message=message):
                self.assertTrue(title.startswith(names.ALERT))
                self.assertLessEqual(len(title), notify.TITLE_LIMIT)
                self.assertLessEqual(len(message), notify.MESSAGE_LIMIT)
                self.assertRegex(message, r"(?s)^[A-Za-z0-9][^\n{}]*([.?/]|\.service)$")
                self.assertNotIn(YOURS, message)

    def test_an_alert_promises_the_next_run_only_when_nothing_is_needed_of_you_first(self) -> None:
        fault = ai.Fault
        fixed = "Once that is fixed, the next run catches up."
        ends = {
            fault.LIMIT: "The next run tries again.",
            fault.BUSY: "The next run tries again.",
            fault.TOO_MANY: "The next run tries again.",
            **dict.fromkeys((fault.MISSING, fault.NO_KEY, fault.BLOCKED, fault.UNREACHED, fault.SIGNED_OUT), fixed),
            **dict.fromkeys((fault.WAY_IN, fault.NOT_ALLOWED, fault.NO_CREDIT, fault.SPENT, fault.NO_MODEL), fixed),
            fault.OFF: fixed,
        }
        self.assertEqual(set(ends), set(ai.Fault) - ai.ONE_QUESTION)  # those stop an advert, and not a run
        ask = ai.Ask(rules="", prompt="", model="sonnet")
        stops = [(llm.explained(ai.PROVIDERS["claude-code"], ai.Failed(why), ask), end) for why, end in ends.items()]
        stops.append((llm.CallLimitError(200), "The first run after midnight catches up."))
        stops.append(
            (llm.MonthError(Reason("Long.", "Raise monthly_budget, or wait for next month.")), "for next month.")
        )
        for stop, end in stops:
            with self.subTest(end, stop=stop):
                rest = end.replace("tries again", "tries the rest").replace("catches up", "does the rest")
                with mock.patch.object(run, "review", side_effect=stop):
                    self.assertTrue(
                        short(stop_of(lambda: run.review_and_pay([], [], self.cfg, review.Kept(None)))).endswith(end)
                    )
                    done = [{"verdict": {"decision": "exclude"}}]
                    partway = run.stopped_partway(
                        done, 2, 0, run.review_and_pay(done, [], self.cfg, review.Kept(None))[1]
                    )
                self.assertTrue(short(partway).startswith("1 of 2 adverts was reviewed. "))
                self.assertTrue(short(partway).endswith(rest), short(partway))
                assert isinstance(stop, llm.UnavailableError)
                with mock.patch.object(llm, "signed_out", return_value=stop):
                    self.assertTrue(short(stop_of(lambda: llm.stop_if_signed_out(self.cfg, "review"))).endswith(end))

    def test_a_token_that_ran_out_is_renewed_as_signing_in_changes_nothing_while_it_is_set(self) -> None:
        ask, out = ai.Ask(rules="", prompt="", model="sonnet"), ai.Failed(ai.Fault.SIGNED_OUT)
        for token, step in (
            ("", "Run claude on the computer with rolecrawl, and sign in."),
            ("kept secret", "Renew CLAUDE_CODE_OAUTH_TOKEN with claude setup-token."),
        ):
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": token}):
                why = llm.explained(ai.PROVIDERS["claude-code"], out, ask).why
            self.assertEqual(short(why), f"Claude is signed out. {step}")
        with in_the_container(), mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": ""}):
            why = llm.explained(ai.PROVIDERS["claude-code"], out, ask).why
        self.assertEqual(short(why), "Claude is signed out. Put CLAUDE_CODE_OAUTH_TOKEN in .env on the server.")

    def test_when_every_review_failed_the_alert_says_where_the_thing_to_check_is(self) -> None:
        failed = [{"verdict": {"decision": "error", "fault": "REFUSED"}}] * 10
        why = run.none_reviewed(failed, self.cfg)
        self.assertTrue(short(why).endswith(" Status.md says what to check. The next run tries again."), short(why))

    def test_what_an_alert_leaves_out_is_still_in_its_other_place(self) -> None:
        why = Reason("The long reason, with all there is to know of it.", "Short.")
        cut_short = llm.UnavailableError(why)
        status, card = self.cfg["tracker_dir"] / "Status.md", self.cfg["roles_dir"] / "Acme.md"
        note = self.cfg["roles_dir"] / ROLE / "Application.md"
        log = Path("the log")

        def drafted() -> None:
            self.role("Drafting")
            with mock.patch.object(draft, "draft", return_value=draft.Outcome(bad=[str(why)])):
                draft.generate(self.cfg, note.parent)

        def not_added() -> None:
            files.write_text(card, "---\nstatus: Adding\n---\n")
            ended = watch.end(card, names.ADD_FAILED, why, {names.WHY_FAILED.key: why})
            self.watcher.tell_failed(card, ended.why)
            self.watcher.tell_not_added()

        def not_again() -> None:
            index = self.role("Adding")
            self.watcher.tell_not_again(ROLE, undo._filed(self.cfg, note.parent, index, undo._stays(why)).why)

        def waits() -> None:
            self.watcher.wait_for_claude(watch.DRAFTS, cut_short.why)
            self.watcher.show()

        def wrong() -> None:
            self.watcher.tell_settings_wrong(why)
            self.watcher.show()

        cases: tuple[tuple[Callable[[], object], str, Path], ...] = (
            (lambda: run.report_stop(why), why, status),
            (self.watcher.tell_run_stopped, "pipeline.log shows how far it came.", status),
            (lambda: self.cannot_start(["run"], {"hosts": f"It has {why}"}), f"stopped: It has {why}", status),
            (lambda: self.cannot_start(["watch"], {"tools": f"It has {why}"}), f"It has {why}", log),
            (self.hung, f"If it hangs, end process {os.getpid()}, or restart the computer.", status),
            (self.waits_for_the_vault, "If not, the next run is the next one due.", log),
            (waits, why, status),
            (lambda: self.watcher.wait_to_add(why), why, log),
            (drafted, why, note),
            (self.cut_off, "the draft was cut off twice, so it is not tried again by itself.", note),
            (not_added, why, card),
            (not_again, why, note),
            (self.research_waits, f"{YOURS}.md is open.", note),
            (self.skipped, "the status line above all.", log),
            (self.columns, "which is none of the board's.", log),
            (self.held, "or the folder may be read-only.", log),
            (self.cut_notes, f"{ROLE}, Application ", log),
            (wrong, why, status),
        )
        for do, said, where in cases:
            with self.subTest(said, where=where.name):
                self.sent.clear()
                with self.assertLogs(level="DEBUG") as logged:
                    logging.getLogger().debug("tried")  # as some keep it in a note alone
                    do()
                self.assertNotIn(said, " ".join(message for _, message in self.sent))
                self.assertIn(said, "\n".join(logged.output) if where is log else where.read_text(encoding="utf-8"))
        details = "\n".join(call.kwargs["detail"] for call in self.beat.call_args_list)
        for said in (why, "pipeline.log shows how far it came.", "end process", "the next one due"):
            self.assertIn(said, details)
