"""Tests for notify.py and the status note: how you find out that something needs you."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from rolecrawl import notify, publish

from .support import CFG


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

    def test_a_web_address_setting_must_be_a_web_address(self) -> None:
        from rolecrawl import files, settings

        from .support import TEST_CONFIG

        raw = files.read_toml(TEST_CONFIG) | {"notify_url": "ntfy.sh/mytopic"}
        self.assertIn(
            "notify_url: 'ntfy.sh/mytopic' should be a web address starting with http:// or https://",
            settings.problems(raw),
        )


class StatusNote(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = CFG | {"tracker_dir": Path(self.tmp.name), "run_times": ["10:00"], "monthly_budget": 0}

    def test_a_run_that_stops_says_why_and_keeps_the_last_run_that_finished(self) -> None:
        publish.write_status(self.cfg, "2026-12-20 10:07", added=3)
        text = publish.write_status(self.cfg, "2026-12-21 10:01", problem="Claude isn't signed in.").read_text()
        self.assertIn("- **Last run:** 2026-12-20 10:07, 3 roles added", text)
        self.assertIn("- **Last attempt:** 2026-12-21 10:01, stopped: Claude isn't signed in.", text)

    def test_the_next_run_that_finishes_clears_the_failed_attempt(self) -> None:
        publish.write_status(self.cfg, "2026-12-21 10:01", problem="No network.")
        text = publish.write_status(self.cfg, "2026-12-22 10:05", added=1).read_text()
        self.assertIn("- **Last run:** 2026-12-22 10:05, 1 role added", text)
        self.assertNotIn("- **Last attempt:**", text)

    def test_a_first_run_that_stops_says_none_has_finished(self) -> None:
        text = publish.write_status(self.cfg, "2026-12-21 10:01", problem="No network.").read_text()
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
            status = (Path(tmp) / "Status.md").read_text()
            self.assertIn("stopped: no network after 10 minutes", status)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], "rolecrawl: the run stopped")
        beat.assert_called_once()
        self.assertFalse(beat.call_args.kwargs["ok"])

    def test_a_settings_error_reaches_the_alert_and_heartbeat_without_your_values(self) -> None:
        from rolecrawl import run, settings

        def bad_settings() -> None:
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
        self.assertIn("review failed for Acme, Engineer: the reason is in", said)

    def test_a_preview_run_reports_nothing(self) -> None:
        from rolecrawl import run

        with (
            mock.patch.object(run, "run", side_effect=SystemExit("only 0 listings")),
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
            evidence.write_text(files.find("templates/Evidence.md").read_text())
            self.assertGreater(len(run.unfilled_evidence(CFG | {"evidence_file": str(evidence)})), 3)
            evidence.write_text("# Evidence\n\nBuilt the checkout at Acme [see the case study](https://example.org).\n")
            self.assertEqual(run.unfilled_evidence(CFG | {"evidence_file": str(evidence)}), [])


class HelpBeforeSetup(unittest.TestCase):
    def test_a_commands_help_works_with_no_settings_file(self) -> None:
        import os

        from rolecrawl import common

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.dict(os.environ, {"ROLECRAWL_CONFIG": str(Path(tmp) / "none.toml")}),
        ):
            with mock.patch("sys.argv", ["rolecrawl draft", "--help"]):
                self.assertIn("vault", common.config())
            with mock.patch("sys.argv", ["rolecrawl run"]), self.assertRaises(SystemExit):
                common.config()
