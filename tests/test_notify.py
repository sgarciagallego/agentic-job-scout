"""Tests for notify.py and the status note: how you find out that something needs you."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import urlsplit
from urllib.request import url2pathname

from rolecrawl import files, notify, publish, settings
from rolecrawl.common import Config

from .support import CFG, TEST_CONFIG, posix_only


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
            notify.send(CFG | {"notify_url": "https://example.org/hook"}, "rolecrawl: a draft needs you", "Leeds")
        self.assertIn("rolecrawl: a draft needs you", logs.output[0])
        self.assertNotIn("Leeds", logs.output[0])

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
            "problems": lambda cfg: notify.send(cfg, "rolecrawl: a draft needs you", "Acme: too long."),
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
            (1, 0, "rolecrawl: 1 new role: Open your board to decide."),
            (1, 1, "rolecrawl: 1 new role: It is rated High. Open your board to decide."),
            (4, 1, "rolecrawl: 4 new roles: 1 is rated High. Open your board to decide."),
            (4, 2, "rolecrawl: 4 new roles: 2 are rated High. Open your board to decide."),
        ):
            with self.subTest(n=n, high=high):  # the desktop has the summary of the run (publish.notify)
                self.assertEqual(self.sent(partial(notify.new_roles, n=n, high=high)), ([says], []))

    def test_one_card_that_could_not_be_added_is_named_and_several_are_counted_with_a_shared_reason(self) -> None:
        for why, title, message in (
            ({"Acme": "It is gone."}, "rolecrawl: an advert could not be added", "Acme: It is gone."),
            (
                {"Acme": "It is gone.", "Bolt": "It is gone."},
                "rolecrawl: 2 adverts could not be added",
                "It is gone. That goes for each of them.",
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
            (["Acme", "Bolt", "Crux"], "rolecrawl: 3 drafts ready", "Read each one before you send it."),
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
            self.shown("linux", "rolecrawl: a draft needs you", "Acme"),
            ["/usr/bin/notify-send", "-u", "critical", *mark, "rolecrawl: a draft needs you", "Acme"],
        )
        self.assertEqual(
            self.shown("linux", "rolecrawl", "2 new roles", urgent=False),
            ["/usr/bin/notify-send", *mark, "rolecrawl", "2 new roles"],
        )

    def test_a_missing_mark_never_stops_an_alert(self) -> None:
        with mock.patch.object(notify, "ICON", "file:///gone/icon.svg"):
            args = self.shown("linux", "rolecrawl: a draft needs you", "Acme")
        self.assertEqual(args[-2:], ["rolecrawl: a draft needs you", "Acme"])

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
            notify.desktop("rolecrawl: a draft needs you", "Acme")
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
                        notify.desktop("rolecrawl: a draft needs you", "Acme, a secret line")
                    self.assertIn("rolecrawl: a draft needs you", logs.output[0])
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
            ["rolecrawl", "2 new roles in your tracker"],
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
        publish.write_status(self.cfg, "2026-12-20 10:07", added=3)
        text = publish.write_status(self.cfg, "2026-12-21 10:01", problem="Claude is signed out.").read_text(
            encoding="utf-8"
        )
        self.assertIn("- **Last run:** 2026-12-20 10:07, 3 roles added", text)
        self.assertIn("- **Last attempt:** 2026-12-21 10:01, stopped: Claude is signed out.", text)

    def test_a_reason_that_opens_with_stopped_says_it_once(self) -> None:
        note = publish.write_status(self.cfg, "2026-12-21 10:01", problem="Stopped partway: the disk is full.")
        self.assertIn(
            "- **Last attempt:** 2026-12-21 10:01, stopped partway: the disk is full.", note.read_text(encoding="utf-8")
        )

    def test_the_next_run_that_finishes_clears_the_failed_attempt(self) -> None:
        publish.write_status(self.cfg, "2026-12-21 10:01", problem="No network.")
        text = publish.write_status(self.cfg, "2026-12-22 10:05", added=1).read_text(encoding="utf-8")
        self.assertIn("- **Last run:** 2026-12-22 10:05, 1 role added", text)
        self.assertNotIn("- **Last attempt:**", text)

    def test_a_first_run_that_stops_says_none_has_finished(self) -> None:
        text = publish.write_status(self.cfg, "2026-12-21 10:01", problem="No network.").read_text(encoding="utf-8")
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
            mock.patch("rolecrawl.common.hung_run", return_value=("", False)),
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
        from rolecrawl import files, run

        with tempfile.TemporaryDirectory() as tmp:
            evidence = Path(tmp) / "Evidence.md"
            evidence.write_text(files.find("templates/Evidence.md").read_text(encoding="utf-8"), encoding="utf-8")
            self.assertGreater(len(run.unfilled_evidence(CFG | {"evidence_file": str(evidence)})), 3)
            evidence.write_text(
                "# Evidence\n\nBuilt the checkout at Acme [see the case study](https://example.org).\n",
                encoding="utf-8",
            )
            self.assertEqual(run.unfilled_evidence(CFG | {"evidence_file": str(evidence)}), [])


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

        from rolecrawl import common

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(Path(tmp) / "none.toml")}),
        ):
            for argv in (["rolecrawl draft", "--help"], ["rolecrawl run"]):
                with self.subTest(argv=argv), mock.patch("sys.argv", argv), self.assertRaises(SystemExit):
                    common.config()

    def test_settings_are_read_once_and_only_when_first_needed(self) -> None:
        import importlib
        import sys

        import rolecrawl
        from rolecrawl import collect

        with (
            mock.patch.dict(sys.modules),
            mock.patch.object(rolecrawl, "collect", collect),  # the package keeps the module every other test uses
            mock.patch("rolecrawl.common.config", return_value=CFG) as config,
        ):
            sys.modules.pop("rolecrawl.collect")
            fresh = importlib.import_module("rolecrawl.collect")
            config.assert_not_called()
            self.assertEqual(fresh.QUERIES, list(CFG["search_terms"]))
            self.assertTrue(fresh.title_ok("Frontend Engineer"))
            config.assert_called_once()
        self.assertIs(sys.modules["rolecrawl.collect"], collect)


class SettingsReadOnce(unittest.TestCase):
    def test_threads_that_need_the_settings_at_once_read_them_once_and_all_see_them(self) -> None:
        import importlib
        import sys
        import threading
        import time

        import rolecrawl
        from rolecrawl import check_docs, collect, verify_claims  # loaded, so each can be put back

        def slow(*_: object) -> dict[str, object]:
            time.sleep(0.05)  # long enough for every thread to arrive while the first is reading
            return CFG

        assert check_docs and collect and verify_claims
        for name, needed in (("collect", "QUERIES"), ("verify_claims", "NAME"), ("check_docs", "PROSE")):
            with (
                self.subTest(name),
                mock.patch.dict(sys.modules),
                mock.patch.object(rolecrawl, name, getattr(rolecrawl, name)),
                mock.patch.object(rolecrawl, "verify_claims", verify_claims),
                mock.patch.object(rolecrawl, "collect", collect),
                mock.patch.object(rolecrawl, "check_docs", check_docs),
                mock.patch("rolecrawl.common.config", side_effect=slow) as config,
            ):
                for m in ("rolecrawl.check_docs", "rolecrawl.verify_claims", "rolecrawl.collect"):
                    sys.modules.pop(m, None)
                fresh = importlib.import_module(f"rolecrawl.{name}")
                seen: list[object] = []

                def use(module: Any, attribute: str, into: list[object]) -> None:
                    module._load()
                    into.append(vars(module).get(attribute))

                threads = [threading.Thread(target=use, args=(fresh, needed, seen)) for _ in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(len(seen), 4)
                self.assertNotIn(None, seen)
                self.assertEqual(
                    config.call_count, 2 if name == "check_docs" else 1
                )  # check_docs reads verify_claims' too
